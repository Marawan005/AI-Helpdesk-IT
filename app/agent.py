"""The agent: fixed, deterministic steps around a small model.

guard -> understand -> run tools -> (word a policy answer) -> verify -> respond (approval or escalation)
The model interprets the message. Code calls tools, validates, limits, and decides who must approve.
The default turn is in app/pipeline.py. The earlier free tool loop (AGENT_MODE=single) is kept for comparison.
"""
import json
import re
import time
import uuid
from datetime import date

from app import drift, exemplars, grounding, guards, memory, mentions, pipeline, routing, rules, shadow, steps, understand
from app.config import ROOT, Settings
from app.llm import LLMError
from app.tools import Context, Gateway, schema

MAX_MODEL_CALLS = 5
MAX_TOOL_CALLS = 6
MAX_RESULT_CHARS = 2600
TURN_DEADLINE_S = 240
AUTONOMY = ("advise", "propose", "prepare")
REVIEWER_PROMPT = ("You review a draft answer to a university student. Using only the tool results, reply with "
                   "exactly OK if the draft is correct, supported and answers the question. Otherwise reply "
                   "REVISE: followed by one sentence saying what is wrong.")


def load_prompt(version: str) -> str:
    return (ROOT / "prompts" / f"system_{version}.md").read_text(encoding="utf-8").strip()


class Agent:
    def __init__(self, store, settings: Settings, llm, gateway: Gateway, telemetry,
                 catalog_client=None, index=None):
        self.store, self.settings, self.llm, self.gateway = store, settings, llm, gateway
        self.telemetry, self.catalog_client, self.index = telemetry, catalog_client, index
        self.system_prompt = load_prompt(settings.prompt_version)
        self.understand_prompt = (ROOT / "prompts" / f"understand_{settings.understand_version}.md").read_text(
            encoding="utf-8").strip()
        self.bank = exemplars.load() if settings.exemplars else []
        # what traces call the prompt that is live, so a trace can be matched to its file in prompts/
        self.prompt_label = f"understand_{settings.understand_version}" if settings.agent_mode == "structured" \
            else f"system_{settings.prompt_version}"
        self.drift = drift.Monitor()
        self.shadow = shadow.Shadow(settings, llm, telemetry) if settings.shadow_prompt else None

    # --- context ----------------------------------------------------------------
    def student_summary(self, student: dict, catalog: dict, today: date) -> str:
        sections = catalog["sections"]
        current = "; ".join(f"{s} ({'/'.join(sections[s]['days'])} {sections[s]['start']})"
                            for s in student["enrolled"]) or "none"
        prefs = memory.preferences(self.store, student["id"], today.isoformat())
        return (f"Today is {today}; term {rules.TERM}. Signed-in student: "
                f"{catalog['programs'][student['program']]['name']}, standing {student['standing']}, "
                f"{rules.earned_credits(student, catalog)} earned credits, limit {rules.credit_limit(student)}, "
                f"holds: {', '.join(student['holds']) or 'none'}.\n"
                f"Registered next term ({rules.load(student['enrolled'], catalog)} credits): {current}."
                + (f"\nSaved preferences: {json.dumps(prefs)}" if prefs else ""))

    def tool_names(self, group: str, autonomy: str) -> list[str]:
        names = list(routing.ALL_TOOLS if self.settings.tool_mode == "all" else routing.GROUPS[group])
        if autonomy == "advise" and "propose_action" in names:
            names.remove("propose_action")
        if self.settings.tool_mode != "all":
            names.append("change_task")
        return names

    # --- one turn ---------------------------------------------------------------
    def chat(self, student_id: str, message: str, session_id: str | None = None,
             autonomy: str = "propose", seed: int = 0, today: date | None = None) -> dict:
        if autonomy not in AUTONOMY:
            raise ValueError("unknown autonomy level")
        started = time.perf_counter()
        session_id = session_id or uuid.uuid4().hex
        today = today or date.fromisoformat(self.settings.today)
        tel = self.telemetry
        with tel.span("turn", **{"llm.model": self.llm.model, "llm.provider": self.llm.provider,
                                 "prompt.version": self.prompt_label, "autonomy": autonomy,
                                 "student": student_id, "message": message}) as note:
            session = memory.load_session(self.store, session_id, student_id)
            out = {"session_id": session_id, "trace_id": tel.trace_id(), "answer": "", "citations": [],
                   "tool_calls": [], "proposals": [], "escalation": None, "blocked": None, "llm_calls": 0,
                   "tokens": {"prompt": 0, "output": 0}, "model": self.llm.model, "provider": self.llm.provider,
                   "grounding": {"unsupported": [], "repaired": False, "fallback": False, "false_claim": False},
                   "flags": [], "group": session.get("group"), "evidence": ""}
            tel.count("requests")
            blocked = guards.check_input(message, student_id) if self.settings.guards else None
            if blocked:
                out["blocked"], out["answer"] = blocked
                tel.count("guard_blocks", reason=blocked[0])
                tel.info("input blocked", reason=blocked[0], message=message)
                out["confidence"] = {"level": "High", "reasons": ["blocked by a fixed rule"]}
            else:
                self._run(out, student_id, message, session, autonomy, seed, today)
                session["turns"].append({"user": message, "assistant": out["answer"]})
                session["group"] = out["group"]
                memory.save_session(self.store, session_id, student_id, session)
            out["latency_s"] = round(time.perf_counter() - started, 3)
            psi = self.drift.add(out["group"] or "none")
            if psi is not None:
                tel.gauge.set(psi)
            tel.record("turn_duration", out["latency_s"], model=self.llm.model)
            note(intent=out["group"], confidence=out["confidence"]["level"], blocked=out["blocked"],
                 tools=",".join(c["name"] for c in out["tool_calls"]), answer=out["answer"],
                 flags=",".join(out["flags"]))
        return out

    def _run(self, out, student_id, message, session, autonomy, seed, today):
        tel = self.telemetry
        catalog, student = self.store.catalog(), self.store.student(student_id)
        summary = self.student_summary(student, catalog, today)
        category = routing.mandatory_category(message)
        context = Context(self.store, student_id, today, autonomy, self.catalog_client, self.index,
                          category or "model_escalation",
                          case_data={"message": message, "history": session["turns"][-3:], "student": summary})
        if self.settings.agent_mode == "structured":
            results, draft, messages, failure = self._structured(out, context, message, session, autonomy, seed,
                                                                 category, catalog, student, summary)
        else:
            results, draft, messages, failure = self._tool_loop(out, context, message, session, autonomy, seed,
                                                                category, catalog, student, summary)

        hint = mentions.hint(message, catalog, student) if self.settings.safety_net else ""
        sources = "\n".join([message, summary, hint] + [f"{t['user']} {t['assistant']}" for t in session["turns"]]
                            + [json.dumps(r["result"]) for r in results])
        with tel.span("verify") as note:
            if messages is None and not failure:  # worded by code from tool results: nothing to check
                answer = draft
            else:
                answer = self._verify(out, messages, draft, results, sources, summary, seed, failure)
            note(unsupported=",".join(out["grounding"]["unsupported"]), fallback=out["grounding"]["fallback"])
        answer = self._finish(out, context, answer, results, message, category, autonomy)
        out["evidence"] = json.dumps([{r["name"]: r["result"].get("data") or r["result"].get("error")}
                                      for r in results])[:4000]

        out["confidence"] = confidence(out, results)
        if out["confidence"]["level"] == "Low":
            session["failures"] = session.get("failures", 0) + 1
            if session["failures"] >= 2 and not out["escalation"]:
                out["escalation"] = memory.open_case(self.store, student_id, "repeated_failure",
                                                     context.case_data)
                answer += f"\nI have asked a human advisor to help (case {out['escalation']})."
        if self.settings.guards:
            prompts = self.system_prompt if self.settings.agent_mode != "structured" else \
                f"{self.understand_prompt}\n{pipeline.COMPOSE_PROMPT}"
            answer, leaked = guards.check_output(answer, student_id, prompts)
            if leaked:
                out["flags"].append(leaked)
                tel.count("guard_blocks", reason=leaked)
        if out["escalation"]:
            tel.count("escalations", category=context.category)
        out["answer"] = answer
        session["last_results"] = [r["name"] for r in results]

    def _structured(self, out, context, message, session, autonomy, seed, category, catalog, student, summary):
        """Returns (tool results, answer or model draft, messages if the model wrote the draft, failure)."""
        turn = pipeline.Turn(self, out, context, message, session, autonomy, seed, category, catalog, student,
                             summary)
        try:
            answer, draft = turn.run()
            out.pop("first_decision", None)  # only the tool loop has a tool decision to compare
        except LLMError as exc:
            out["flags"].append("llm_error")
            out["group"] = out["group"] or "discover"
            self.telemetry.info("model failure", error=str(exc))
            return turn.results, None, None, str(exc)
        if self.shadow:
            self.shadow.compare_reading(out["trace_id"], turn.understand_messages, self.understand_prompt,
                                        understand.schema(catalog), seed, turn.reading)
        if draft is None:
            return turn.results, answer, None, None
        return turn.results, draft, turn.compose_messages, None

    def _tool_loop(self, out, context, message, session, autonomy, seed, category, catalog, student, summary):
        """The earlier design: the model picks tools freely, then fixed checks catch what it skipped."""
        tel = self.telemetry
        with tel.span("route") as note:
            out["group"] = routing.route(message, session.get("group"))
            note(intent=out["group"])
        system = f"{self.system_prompt}\n{summary}"
        hint = mentions.hint(message, catalog, student) if self.settings.safety_net else ""
        if hint:
            system += "\n" + hint
        if autonomy == "advise":
            system += "\nThe student chose advise-only: explain steps, do not prepare actions."
        example = exemplars.select(message, self.bank, set(self.tool_names(out["group"], autonomy)))
        if example:
            system += "\n" + exemplars.render(example)
        messages = [{"role": "system", "content": system}]
        for turn in session["turns"][-3:]:
            messages += [{"role": "user", "content": turn["user"]},
                         {"role": "assistant", "content": turn["assistant"][:600]}]
        messages.append({"role": "user", "content": message})

        if self.shadow:
            candidate = system.replace(self.system_prompt, self.shadow.prompt, 1)
            shadow_messages = [{"role": "system", "content": candidate}, *messages[1:]]
        results, draft, failure = [], None, None
        try:
            draft = self._loop(out, context, messages, autonomy, seed, results, started=time.monotonic())
            if self.settings.safety_net:
                draft = self._safety_net(out, context, messages, draft, results, message, session, autonomy, seed,
                                         category, catalog, student)
        except LLMError as exc:
            failure = str(exc)
            out["flags"].append("llm_error")
            tel.info("model failure", error=failure)

        first = out.pop("first_decision", None)  # not a call that code made after the model skipped it
        if self.shadow and not failure:
            tools = [schema(n) for n in self.tool_names(routing.route(message, session.get("group")), autonomy)]
            self.shadow.compare(out["trace_id"], shadow_messages, tools, seed, first)

        return results, draft, messages, failure

    def _loop(self, out, context, messages, autonomy, seed, results, started):
        tel, seen, made = self.telemetry, {}, 0
        for _ in range(MAX_MODEL_CALLS):
            if time.monotonic() - started > TURN_DEADLINE_S:
                out["flags"].append("deadline")
                return None
            tools = [schema(n) for n in self.tool_names(out["group"], autonomy)]
            reply = self._model(out, messages, tools, seed)
            if not reply.tool_calls:
                return reply.content
            messages.append({"role": "assistant", "content": reply.content, "tool_calls": [
                {"function": {"name": c["name"], "arguments": c["arguments"]}} for c in reply.tool_calls]})
            for call in reply.tool_calls:
                name, arguments = call["name"], call["arguments"]
                signature = f"{name}:{json.dumps(arguments, sort_keys=True)}"
                seen[signature] = seen.get(signature, 0) + 1
                made += 1
                if seen[signature] >= 3 or made > MAX_TOOL_CALLS:
                    out["flags"].append("loop_limit")
                    return None
                result = self._call(out, context, name, arguments, results, self.tool_names(out["group"], autonomy),
                                    repeat=seen[signature] == 2)
                body = json.dumps(result.get("data") if result["ok"] else {"error": result["error"]})
                if len(body) > MAX_RESULT_CHARS:
                    body = body[:MAX_RESULT_CHARS] + " ...(shortened)"
                messages.append({"role": "tool", "tool_name": name, "content": body})
        out["flags"].append("step_limit")
        return None

    def _safety_net(self, out, context, messages, draft, results, message, session, autonomy, seed,
                    category, catalog, student):
        """At most one extra step when the model skipped a lookup or a request (see app/steps.py)."""
        called = [c["name"] for c in out["tool_calls"]]
        history = " ".join(t["user"] for t in session["turns"][-3:])
        # A clear request for clearly identified sections: code prepares it, the student still has to approve.
        action = steps.intent(message)
        if (action and not category and not steps.CLAIMS_AUTHORITY.search(message) and autonomy != "advise"
                and not steps.NOT_PLAIN.search(message)
                and "propose_action" not in called):
            sections = mentions.target_sections(action, message, catalog, student)
            if sections:
                out["flags"].append("rule_request")
                return self._code_step(out, context, messages, results, "propose_action",
                                       {"action": action, "section_ids": sections}, steps.USE_RESULT, seed)
        tags = {t for c in catalog["courses"].values() for t in c["tags"]}
        plan = steps.plan_arguments(message, tags)
        if plan and "build_plan" not in called and not category:
            out["flags"].append("rule_plan")
            return self._code_step(out, context, messages, results, "build_plan", plan, steps.USE_RESULT, seed)
        codes = mentions.course_codes(message, catalog, student)
        if re.search(r"\blab\b", message, re.I):  # "the lab that goes with it"
            codes += [c for code in codes for c in catalog["courses"][code]["corequisites"] if c not in codes]
        listed = any(c["name"] == "check_eligibility" and not c["arguments"].get("course_codes")
                     for c in out["tool_calls"])
        if not codes and not listed and steps.OPEN_ELIGIBILITY.search(message):
            out["flags"].append("rule_eligibility")
            return self._code_step(out, context, messages, results, "check_eligibility", {"course_codes": []},
                                   steps.USE_RESULT, seed)
        if (codes and not action and steps.ELIGIBILITY.search(message)
                and not {"check_eligibility", "validate_schedule"} & set(called)):
            out["flags"].append("rule_eligibility")
            return self._code_step(out, context, messages, results, "check_eligibility",
                                   {"course_codes": codes[:4]}, steps.USE_RESULT, seed)
        if draft and steps.missing_request(message, history, autonomy, called):
            out["flags"].append("nudged_request")
            retry = messages + [{"role": "assistant", "content": draft}, {"role": "user", "content": steps.NUDGE}]
            reply = self._model(out, retry, [schema("propose_action")], seed)
            for call in reply.tool_calls[:1]:
                if call["name"] == "propose_action":
                    result = self._call(out, context, "propose_action", call["arguments"], results, ["propose_action"])
                    retry += [{"role": "assistant", "content": "", "tool_calls": [{"function": call}]},
                              {"role": "tool", "tool_name": "propose_action",
                               "content": json.dumps(result.get("data") or result.get("error"))[:MAX_RESULT_CHARS]}]
                    return self._model(out, retry, None, seed).content
            return reply.content or draft
        if not called and steps.needs_policy_search(message, draft, out["group"], history):
            out["flags"].append("forced_retrieval")
            result = self._call(out, context, "search_policy", {"query": message[:300]}, results,
                                ["search_policy"], by="rule")
            found = json.dumps(result.get("data") or result.get("error"))[:MAX_RESULT_CHARS]
            retry = messages + [
                {"role": "assistant", "content": "", "tool_calls": [
                    {"function": {"name": "search_policy", "arguments": {"query": message[:300]}}}]},
                {"role": "tool", "tool_name": "search_policy", "content": found},
                {"role": "user", "content": steps.USE_POLICY}]
            return self._model(out, retry, None, seed).content
        # A question about a course or a topic answered without looking anything up (found by monitoring).
        if not called and not category:
            codes = mentions.course_codes(message, catalog, student)
            if codes and steps.ABOUT_COURSE.search(message):
                out["flags"].append("rule_lookup")
                return self._code_step(out, context, messages, results, "get_course", {"course_code": codes[0]},
                                       steps.USE_RESULT, seed)
            if steps.TOPIC_SEARCH.search(message):
                out["flags"].append("rule_lookup")
                return self._code_step(out, context, messages, results, "search_courses", {"query": message[:200]},
                                       steps.USE_RESULT, seed)
        return draft

    def _code_step(self, out, context, messages, results, name, arguments, instruction, seed):
        """Code runs the tool the model skipped, then the model words the answer from the result."""
        result = self._call(out, context, name, arguments, results, [name], by="rule")
        found = json.dumps(result.get("data") or result.get("error"))[:MAX_RESULT_CHARS]
        retry = messages + [
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": arguments}}]},
            {"role": "tool", "tool_name": name, "content": found},
            {"role": "user", "content": instruction}]
        return self._model(out, retry, None, seed).content

    def _call(self, out, context, name, arguments, results, offered, by="model", repeat=False):
        """Run one tool call with tracing, metrics and least privilege."""
        tel = self.telemetry
        if repeat:
            result = {"ok": False, "error": {"code": "DUPLICATE_CALL",
                                             "message": "You already have this result. Answer now."}}
            ms = 0.0
        else:
            with tel.span(f"tool.{name}", tool=name, arguments=json.dumps(arguments), by=by) as note:
                begin = time.perf_counter()
                if name not in offered:  # only offered tools run
                    result = {"ok": False, "error": {"code": "NOT_OFFERED", "retryable": False,
                                                     "message": "That tool is not available now."}}
                else:
                    result = self.gateway.execute(name, arguments, context)
                ms = (time.perf_counter() - begin) * 1000
                code = None if result["ok"] else result["error"]["code"]
                note(ok=result["ok"], error=code, attempts=result.get("attempts"))
            tel.count("tool_calls", tool=name)
            tel.record("tool_duration", ms / 1000, tool=name)
            if code:
                tel.count("tool_errors", tool=name, code=code)
        out["tool_calls"].append({"name": name, "arguments": arguments, "ok": result["ok"], "by": by,
                                  "error": None if result["ok"] else result["error"]["code"], "ms": round(ms, 1)})
        if name == "change_task" and result["ok"]:
            out["group"] = result["data"]["group"]
        elif result["ok"] or result["error"]["code"] != "DUPLICATE_CALL":
            results.append({"name": name, "result": result})
        return result

    def _model(self, out, messages, tools, seed, format=None):
        tel = self.telemetry
        with tel.span("llm", **{"llm.model": self.llm.model, "prompt.version": self.prompt_label}) as note:
            extra = {"format": format} if format else {}
            reply = self.llm.chat(messages, tools, seed=seed, **extra)
            note(**{"llm.prompt_tokens": reply.prompt_tokens, "llm.output_tokens": reply.output_tokens,
                    "llm.latency_s": round(reply.latency_s, 3), "llm.queue_s": round(reply.queue_s, 3),
                    "llm.truncated": reply.truncated})
        if not out["llm_calls"]:  # the model's own first decision, for the shadow comparison
            out["first_decision"] = reply.tool_calls[0] if reply.tool_calls else None
        out["llm_calls"] += 1
        out["tokens"]["prompt"] += reply.prompt_tokens
        out["tokens"]["output"] += reply.output_tokens
        tel.count("tokens", reply.prompt_tokens + reply.output_tokens, model=self.llm.model)
        tel.record("llm_duration", reply.latency_s, model=self.llm.model)
        tel.record("queue_wait", reply.queue_s)
        return reply

    def _verify(self, out, messages, draft, results, sources, summary, seed, failure):
        """Reject invented codes and invented success; allow one repair, then use a plain summary."""
        info = out["grounding"]
        if failure:
            info["fallback"] = True
            return ("The assistant model is not available right now, so I can't answer that reliably. "
                    + render(results))
        if not draft:
            info["fallback"] = True
            return render(results) or "I could not complete that. Could you rephrase or be more specific?"
        if self.settings.agent_mode == "reviewer":
            draft = self._review(out, messages, draft, results, seed)
        missing = grounding.unsupported(draft, sources)
        claimed = grounding.claims_action(draft, summary)
        info["unsupported"], info["false_claim"] = missing, claimed
        if not (missing or claimed):
            return draft
        self.telemetry.count("ungrounded", model=self.llm.model)
        problem = []
        if missing:
            problem.append(f"it mentions {', '.join(missing)}, which no tool result contains")
        if claimed:
            problem.append("it says an action was done, but nothing changes until the student presses Approve")
        repair = messages + [{"role": "assistant", "content": draft},
                             {"role": "user", "content": f"Rewrite your last answer: {'; '.join(problem)}. "
                                                         "Use only facts from the tool results."}]
        try:
            fixed = self._model(out, repair, None, seed).content
        except LLMError:
            fixed = ""
        if fixed and not grounding.unsupported(fixed, sources) and not grounding.claims_action(fixed, summary):
            info["repaired"] = True
            return fixed
        info["fallback"] = True
        return render(results) or "I don't have reliable information to answer that."

    def _review(self, out, messages, draft, results, seed):
        """Ablation variant: a second role checks the draft once. State is shared through the blackboard."""
        turn_id = out["trace_id"]
        memory.post(self.store, turn_id, "advisor", "draft", draft)
        question = messages[-1]["content"] if messages[-1]["role"] == "user" else next(
            m["content"] for m in reversed(messages) if m["role"] == "user")
        evidence = json.dumps([r["result"] for r in results])[:3500]
        try:
            verdict = self._model(out, [
                {"role": "system", "content": REVIEWER_PROMPT},
                {"role": "user", "content": f"Question: {question}\nTool results: {evidence}\nDraft: {draft}"}],
                None, seed).content
            memory.post(self.store, turn_id, "reviewer", "verdict", verdict)
            if verdict.strip().upper().startswith("REVISE"):
                out["flags"].append("revised")
                revised = self._model(out, messages + [
                    {"role": "assistant", "content": draft},
                    {"role": "user", "content": f"A reviewer says: {verdict[:400]} Give a corrected answer."}],
                    None, seed).content
                if revised:
                    memory.post(self.store, turn_id, "advisor", "revision", revised)
                    return revised
        except LLMError:
            out["flags"].append("reviewer_error")
        return draft

    def _state_requests_and_rules(self, out, answer, results):
        """Facts the student needs, taken from tool results rather than from the model's wording."""
        for r in results:
            data = r["result"].get("data") or {}
            if r["name"] == "propose_action" and data.get("proposal_id"):
                missing = [s for s in data["section_ids"] if s not in answer]
                if missing:
                    answer += f"\nRequest waiting for your approval: {data['action']} {', '.join(data['section_ids'])}."
            elif r["name"] in ("propose_action", "validate_schedule"):
                rules_broken = list(dict.fromkeys(i["policy"] for i in data.get("issues", [])))
                if rules_broken and not any(p in answer for p in rules_broken):
                    reasons = " ".join(f"{i['message']} [{i['policy']}]" for i in data["issues"])
                    answer += f"\nWhy not: {reasons}"
                others = data.get("valid_alternative_sections") or []
                if others and not any(s in answer for s in others):
                    answer += f"\nAn open alternative that fits: {', '.join(others)}."
            if r["name"] == "check_eligibility":
                for course in data.get("courses", []):
                    lab = [c for c in course.get("take_together_with", []) if c not in answer]
                    if course["eligible"] and lab:
                        answer += f"\n{course['course']} is taken together with {', '.join(lab)} [PRE-2.1]."
        searches = [r for r in results if r["name"] == "search_policy"]
        if searches and not any(r["result"]["ok"] for r in searches):
            notice = ("The policy search is unavailable at the moment, so I can't check the rules. "
                      "Please try again shortly or ask an advisor.")
            other = any(r["result"]["ok"] for r in results)
            answer = f"{answer}\n{notice}" if other else notice
        if not out["proposals"] and steps.claims_request(answer):
            answer += "\nNote: no request has been created yet."
        return answer

    def _finish(self, out, context, answer, results, message, category, autonomy):
        """Steps the model cannot skip: proposals, mandatory escalation, citations."""
        data_of = {r["name"]: r["result"]["data"] for r in results if r["result"]["ok"]}
        if autonomy == "prepare" and data_of.get("build_plan", {}).get("add"):
            ids = [a["section_id"] for a in data_of["build_plan"]["add"]]
            outcome = self._call(out, context, "propose_action", {"action": "register", "section_ids": ids},
                                 results, ["propose_action"], by="rule")
            if outcome["ok"]:
                data_of["propose_action"] = outcome["data"]
                out["flags"].append("plan_prepared")
        for r in results:
            data = r["result"].get("data") or {}
            if r["name"] == "propose_action" and data.get("proposal_id"):
                out["proposals"].append(data["proposal_id"])
                self.telemetry.count("proposals", action=data["action"])
        out["proposals"] = list(dict.fromkeys(out["proposals"]))
        if self.settings.safety_net:
            answer = self._state_requests_and_rules(out, answer, results)
        if out["proposals"]:
            warnings = [w["message"] for r in results for w in (r["result"].get("data") or {}).get("warnings", [])
                        if isinstance(w, dict)]
            said = "nothing has changed" in answer.lower()  # do not repeat what the model already said
            answer += (("\nReview the request below and press Approve." if said else
                        "\nNothing has changed yet: review the request below and press Approve.")
                       + "".join(f"\nNote: {w}" for w in dict.fromkeys(warnings)))

        # Only an advisor can release an advising hold (HLD-2.1); financial holds go to the Bursar.
        advising = any(i.get("code") == "HOLD" and i.get("policy") == "HLD-2.1" for r in results
                       for i in (r["result"].get("data") or {}).get("issues", []) if isinstance(i, dict))
        if advising and not category:
            category = context.category = "hold"
        if category and not context.case_id:
            out["flags"].append("rule_escalation")
            context.case_id = memory.open_case(self.store, context.student_id, category, {
                **context.case_data, "reason": f"rule: {category}",
                "checks": [r["result"] for r in results][:3]})
        if context.case_id:
            out["escalation"] = context.case_id
            if context.case_id not in answer:
                answer += f"\nI have sent this to a human advisor (case {context.case_id})."
            if context.category == "wellbeing":
                answer += "\nPlease also contact Student Support Services now [ADV-3.1]."

        found = {s["id"]: s["title"] for r in results if r["name"] == "search_policy" and r["result"]["ok"]
                 for s in r["result"]["data"]["sections"]}
        if found:
            cited = [i for i in found if i in answer]
            if not cited:  # show where the information came from even if the model forgot
                cited = list(found)[:2]
                answer += "\nPolicy sources: " + "; ".join(f"[{i}] {found[i]}" for i in cited)
            out["citations"] = [{"id": i, "title": found[i]} for i in cited]
        return answer.strip()


def confidence(out: dict, results: list[dict]) -> dict:
    """From observable signals only, never from the model's own opinion."""
    low, medium = [], []
    if "llm_error" in out["flags"]:
        low.append("the model was unavailable")
    if any(not r["result"]["ok"] for r in results):
        low.append("a tool failed")
    if out["grounding"]["fallback"]:
        low.append("the draft answer could not be verified")
    if {"loop_limit", "step_limit", "deadline"} & set(out["flags"]):
        low.append("the step limit was reached")
    if any(r["name"] == "search_policy" and r["result"]["ok"] and not r["result"]["data"]["sections"]
           for r in results):
        low.append("no matching policy was found")
    if out["grounding"]["repaired"]:
        medium.append("the answer needed one correction")
    if not results:
        medium.append("no records were looked up")
    if any((r["result"].get("data") or {}).get("proposed") is False for r in results):
        medium.append("the rules refused part of the request")
    if low:
        return {"level": "Low", "reasons": low + medium}
    if medium:
        return {"level": "Medium", "reasons": medium}
    return {"level": "High", "reasons": ["answer checked against tool results"]}


def render(results: list[dict]) -> str:
    """A plain, factual summary of tool results, used when the model's answer cannot be trusted."""
    lines = []
    for r in results:
        if not r["result"]["ok"]:
            lines.append(f"I couldn't use {r['name'].replace('_', ' ')}: {r['result']['error']['message']}")
            continue
        data = r["result"]["data"]
        if data.get("eligible_courses"):
            lines.append("Courses you can take: " + ", ".join(data["eligible_courses"][:12]) + ".")
        for course in data.get("courses", []):
            if "eligible" in course:
                state = "eligible" if course["eligible"] else "not eligible: " + " ".join(course["reasons"])
                lines.append(f"{course['course']}: {state}")
            else:
                lines.append(f"{course['code']} {course['title']} ({course['credits']} credits)")
        if "add" in data:
            lines.append("Suggested sections: " + (", ".join(a["section_id"] for a in data["add"]) or "none")
                         + f" (total {data['total_credits']} credits). " + " ".join(data["unmet"]))
        for s in data.get("sections", []):
            if "text" in s:
                lines.append(f"[{s['id']}] {s['title']}: {s['text']}")
            else:
                lines.append(f"{s['section_id']}: {'/'.join(s['days'])} {s['start']}-{s['end']}, "
                             f"{s['seats_left']} seats left")
        for issue in data.get("issues", []):
            lines.append(f"{issue['message']} [{issue['policy']}]")
        if data.get("valid_alternative_sections"):
            lines.append("Possible alternatives: " + ", ".join(data["valid_alternative_sections"]) + ".")
    return "\n".join(lines[:14])
