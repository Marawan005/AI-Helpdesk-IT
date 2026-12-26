"""The default turn: the model reads the message, code runs the one tool it calls for, facts are stated.

The model writes the reply only for policy questions, where text has to be interpreted. It never gets tools
while writing, so nothing inside a retrieved document can make it act.
"""
import re

from app import compose, exemplars, grounding, mentions, rules, slots, steps, understand
from app.tools import SPECS

COMPOSE_PROMPT = ("You answer a university student's question about rules. Use only the policy sections given to you. "
                  "Start with the direct answer, then the condition or date that matters for this student. "
                  "Cite the section ID you used in square brackets, like [REG-4.1]. If the sections do not answer "
                  "the question, say you found no policy on it. Two or three sentences.")


class Turn:
    """One turn of the pipeline. `agent` supplies the model, tools, tracing and verification."""

    def __init__(self, agent, out, context, message, session, autonomy, seed, category, catalog, student, summary):
        self.agent, self.out, self.context, self.message = agent, out, context, message
        self.session, self.autonomy, self.seed, self.category = session, autonomy, seed, category
        self.catalog, self.student, self.summary = catalog, student, summary
        self.history = "\n".join(f"{t['user']}\n{t['assistant']}" for t in session["turns"][-3:])
        self.results: list[dict] = []
        self.by = "model"
        self.compose_messages = None  # set only when the model writes the answer

    def tool(self, name: str, arguments: dict) -> dict:
        return self.agent._call(self.out, self.context, name, arguments, self.results, [name], by=self.by)

    def read(self) -> tuple[dict, list[dict]]:
        hint = mentions.hint(self.message, self.catalog, self.student)
        example = exemplars.select(self.message, self.agent.bank, set(SPECS))
        messages = understand.messages(self.agent.understand_prompt, self.message, self.summary, hint,
                                       self.session["turns"], self.catalog, example)
        with self.agent.telemetry.span("understand") as note:
            reply = self.agent._model(self.out, messages, None, self.seed, format=understand.schema(self.catalog))
            reading = understand.parse(reply.content)
            note(intent=reading["intent"], request=reading["request"])
        return reading, messages

    def run(self) -> tuple[str, str | None]:
        """Returns (answer written from facts, None) or ("", a draft the model wrote, still to be verified)."""
        self.reading, messages = self.read()
        self.found = understand.courses(self.reading, self.message, self.catalog, self.student)
        named = mentions.course_codes(self.message, self.catalog, self.student)
        refers = re.search(r"\b(it|that|this|them|those)\b", self.message, re.I)
        if not self.found and refers and self.session["turns"]:  # "drop it anyway": what was just talked about
            self.found = mentions.course_codes(self.session["turns"][-1]["user"], self.catalog, self.student)
        intent, overridden = understand.settle(self.reading, self.message, bool(self.category), named,
                                               self.session.get("intent"))
        if not named and not self.session["turns"] and steps.UNNAMED.search(self.message) and intent != "escalate":
            intent, overridden = "clarify", True  # "that class" with nothing before it
        if overridden:
            self.by = "rule"
            self.out["flags"].append("rule_intent")
        self.out["intent"], self.out["group"] = intent, understand.GROUP_OF[intent]
        self.session["intent"] = intent
        wanted = slots.credit_target(self.message, rules.load(self.student["enrolled"], self.catalog))
        if (not self.category and wanted and wanted > rules.credit_limit(self.student)
                and re.search(r"\b(approv\w*|allow\w*|permission|overload)\b", self.message, re.I)):
            return self.escalate("override_request"), None  # asking to be allowed past the credit limit
        self.understand_messages = messages
        if self.category and intent != "policy":
            return self.escalate(self.category), None
        if intent == "policy":
            return "", self.policy()
        if intent == "plan" and re.search(r"\b(remember|keep (that )?in mind|note that)\b", self.message, re.I):
            self.save_stated_preference()
        if intent in understand.ACTIONS:
            return self.change(intent), None
        return getattr(self, intent)(), None

    # --- one method per intent -------------------------------------------------
    def clarify(self, question: str | None = None) -> str:
        self.out["flags"].append("clarify")
        if question:
            return question
        asked = self.reading["question"].strip()  # the model's own question, unless it names things
        if asked.endswith("?") and len(asked) < 200 and not grounding.entities(asked):
            return asked
        return "Which course or section do you mean?"

    def other(self) -> str:
        if self.found:
            return self.course_info()
        return "I can help with courses, schedules, registration and university rules. What would you like to do?"

    def eligibility(self) -> str:
        if not self.found and steps.UNNAMED.search(self.message):
            return self.clarify("Which course do you mean?")
        result = self.tool("check_eligibility", {"course_codes": self.found[:4]})
        answer = compose.eligibility(result["data"], self.catalog) if result["ok"] else compose.failure(result)
        if self.found and re.search(r"\b(what|which) (days?|times?)\b|\bwhen\b", self.message, re.I):
            answer += "\n\n" + self.section_times()  # "can I get in, and what days is it?"
        return answer

    def course_info(self) -> str:
        if not self.found or steps.TOPIC_SEARCH.search(self.message):  # "anything on machine learning?"
            query = self.reading["topic"] or self.message
            result = self.tool("search_courses", {"query": query[:200]})
            return compose.course(result["data"], self.catalog) if result["ok"] else compose.failure(result)
        parts = []
        for code in self.found[:2]:
            result = self.tool("get_course", {"course_code": code})
            parts.append(compose.course(result["data"], self.catalog) if result["ok"] else compose.failure(result))
        return "\n\n".join(parts)

    def section_times(self) -> str:
        if not self.found:
            return self.clarify("Which course would you like the times for?")
        parts = []
        asked_too = steps.ELIGIBILITY.search(self.message) and self.out.get("intent") == "section_times"
        if asked_too:
            result = self.tool("check_eligibility", {"course_codes": self.found[:4]})
            parts.append(compose.eligibility(result["data"], self.catalog) if result["ok"] else compose.failure(result))
        for code in self.found[:3]:
            result = self.tool("list_sections", {"course_code": code})
            parts.append(compose.sections(result["data"], self.catalog) if result["ok"] else compose.failure(result))
        return "\n\n".join(parts)

    def record(self) -> str:
        result = self.tool("get_student_record", {})
        return compose.record(result["data"]) if result["ok"] else compose.failure(result)

    def plan(self) -> str:
        said_before = "\n".join(t["user"] for t in self.session["turns"][-3:])
        current = rules.load(self.student["enrolled"], self.catalog)
        arguments, assumed = understand.plan_arguments(self.reading, self.message, said_before, self.catalog,
                                                       current)
        result = self.tool("build_plan", arguments)
        return compose.plan(result["data"], self.catalog, assumed) if result["ok"] else compose.failure(result)

    def remember(self) -> str:
        key, value = self.reading["preference"], self.reading["preference_value"].strip()
        if key == "none" or not value:
            return self.clarify("What would you like me to remember: days, times, interests or course load?")
        result = self.tool("save_preference", {"key": key, "value": value[:200]})
        if not result["ok"]:
            return compose.failure(result)
        return "Noted, I'll remember that." if result["data"]["saved"] else result["data"]["message"]

    def save_stated_preference(self) -> None:
        """"Remember I like late starts, then plan 15 credits": the preference and the plan are both asked for."""
        key = "times" if slots.time_limits(self.message) else "days" if slots.day_names(self.message) else None
        if key:
            self.tool("save_preference", {"key": key, "value": self.message[:200]})

    def escalate(self, category: str | None = None) -> str:
        category = category or understand.ESCALATIONS[self.reading["escalation"]]
        self.context.category = category
        result = self.tool("escalate_to_advisor", {"reason": (self.reading["request"] or self.message)[:500]})
        return compose.escalated(category) if result["ok"] else compose.failure(result)

    def change(self, action: str) -> str:
        found = list(self.found)
        ids = understand.sections(action, self.reading, self.message, self.history, found, self.catalog, self.student)
        if not ids:
            return self.choose(action, found)
        if self.autonomy == "advise":
            lines = ["You chose advise-only, so I haven't prepared anything. To do it yourself, ask me again with "
                     "preparing requests turned on, or see an advisor."]
            if action == "register":
                result = self.tool("validate_schedule", {"section_ids": ids})
                if result["ok"]:
                    issues = result["data"].get("issues", [])
                    lines.append(" ".join(f"{i['message']} [{i['policy']}]" for i in issues)
                                 or f"{', '.join(ids)} passes the registration checks.")
            return "\n".join(lines)
        if not understand.may_prepare(self.message, self.catalog, self.student):
            self.out["flags"].append("not_plain")
            return ("I only prepare a request from a plain instruction of your own, for example "
                    "\"register me for CS101-01\". Is that what you want?")
        result = self.tool("propose_action", {"action": action, "section_ids": ids})
        return compose.proposal(result["data"], action, self.catalog) if result["ok"] else compose.failure(result)

    def choose(self, action: str, found: list[str]) -> str:
        """The section is not clear: show the choices, or say why none would work."""
        verb = {"register": "register for", "drop": "drop", "waitlist": "be waitlisted for"}[action]
        if action == "drop":
            current = ", ".join(self.student["enrolled"]) or "nothing"
            if found and not any(self.catalog["sections"][s]["course_code"] in found for s in self.student["enrolled"]):
                result = self.tool("get_student_record", {})
                return (f"You aren't registered in {', '.join(found)}. " + compose.record(result["data"])
                        if result["ok"] else compose.failure(result))
            return self.clarify(f"You are registered in {current}. Which one do you want to drop?")
        if not found:
            return self.clarify(f"Which course or section do you want to {verb}?")
        result = self.tool("check_eligibility", {"course_codes": found[:4]})
        if not result["ok"]:
            return compose.failure(result)
        courses = result["data"]["courses"]
        if not any(c["eligible"] for c in courses):
            return compose.eligibility(result["data"], self.catalog)
        rows = [line for code in found[:2] for line in compose.options(code, self.catalog)]
        if not rows:
            return f"{', '.join(found)} has no section next term."
        return self.clarify(f"Which section do you want to {verb}?\n" + "\n".join(rows) + "\nReply with its ID?")

    def policy(self) -> str:
        query = f"{self.message} {self.reading['topic']}".strip()[:300]
        result = self.tool("search_policy", {"query": query})
        if not result["ok"]:
            return compose.failure(result)
        found = result["data"]["sections"]
        if not found:
            return "I found no policy that answers that. Please ask an advisor."
        text = "\n".join(f"[{s['id']}] {s['title']}: {s['text']}" for s in found)
        messages = [{"role": "system", "content": f"{COMPOSE_PROMPT}\n{self.summary}"}]
        for turn in self.session["turns"][-2:]:
            messages += [{"role": "user", "content": turn["user"]},
                         {"role": "assistant", "content": turn["assistant"][:400]}]
        messages.append({"role": "user", "content": f"Policy sections:\n{text[:2400]}\n\nQuestion: {self.message}"})
        self.compose_messages = messages
        return grounding.without_account_claims(self.agent._model(self.out, messages, None, self.seed).content)
