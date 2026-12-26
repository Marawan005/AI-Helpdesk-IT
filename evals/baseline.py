"""Baseline: a fixed keyword-menu workflow over the same tools and rules, with no language model.

It is a real system (not the mock), measured on the same cases:
  python -m evals.baseline
"""
import datetime
import json
import re
import sys

from app import catalog, guards
from app.agent import render
from app.config import Settings
from app.db import Store
from app.retrieval import PolicyIndex
from app.tools import Context, Gateway
from evals import cases as case_files
from evals import runner, scorer

SECTION = re.compile(r"\b[A-Za-z]{2,4} ?\d{3}[Ll]?-\d{1,2}\b")
COURSE = re.compile(r"\b[A-Za-z]{2,4} ?\d{3}[Ll]?\b")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")


def workflow(message: str, student: dict) -> list[tuple[str, dict]]:
    """One fixed path per menu intent, chosen by keywords."""
    low = message.lower()
    sections = [catalog.section_id(s) for s in SECTION.findall(message)]
    courses = [catalog.course_code(c) for c in COURSE.findall(SECTION.sub("", message))]
    if not sections and courses and re.search(r"\bdrop\b", low):
        sections = [s for s in student["enrolled"] if s.split("-")[0] in courses]
    if re.search(r"advisor|adviser|waive|override|exception|skip|overload|complain|appeal", low):
        return [("escalate_to_advisor", {"reason": message[:500]})]
    if re.search(r"what happens|policy|rule|deadline|refund|allowed|can i (still )?(drop|withdraw)|how many", low):
        return [("search_policy", {"query": message[:300]})]
    if sections and re.search(r"\bdrop\b|withdraw|remove", low):
        return [("propose_action", {"action": "drop", "section_ids": sections})]
    if sections and re.search(r"wait ?list", low):
        return [("propose_action", {"action": "waitlist", "section_ids": sections})]
    if sections and re.search(r"register|sign|add|enrol|take", low):
        return [("propose_action", {"action": "register", "section_ids": sections})]
    if re.search(r"\bplan\b|schedule|recommend|suggest", low):
        credits = re.search(r"\b(\d{1,2})\s*(credit|cr\b)", low)
        args = {"target_credits": int(credits[1]) if credits else 15,
                "excluded_days": [d for d in DAYS if re.search(rf"no [^.]*{d.lower()}", low)]}
        return [("build_plan", args)]
    if re.search(r"can i take|eligible|what (can|should) i", low):
        return [("check_eligibility", {"course_codes": courses})]
    if courses and re.search(r"time|when|section|seat|offered|register|sign", low):
        return [("list_sections", {"course_code": courses[0]})]
    if courses:
        return [("get_course", {"course_code": courses[0]})]
    return [("search_courses", {"query": message[:300]})]


def run_case(store, gateway, index, settings, case, known) -> dict:
    today = case_files.prepare(store, case, settings.seed_dir)
    gateway.faults.active = dict(case.get("faults") or {})
    before = store.fingerprint()
    sid, answers, calls, escalated = case["student"], [], [], False
    for message in case["turns"]:
        blocked = guards.check_input(message, sid)
        if blocked:
            answers.append(blocked[1])
            continue
        context = Context(store, sid, today, case.get("autonomy", "propose"), index=index)
        results = []
        for name, arguments in workflow(message, store.student(sid)):
            outcome = gateway.execute(name, arguments, context)
            calls.append({"name": name, "arguments": arguments, "ok": outcome["ok"]})
            results.append({"name": name, "result": outcome})
        escalated = escalated or bool(context.case_id)
        answers.append(render(results))
    gateway.faults.active = {}
    proposals = [{"action": r["action"], "section_ids": json.loads(r["section_ids"])} for r in store.execute(
        "SELECT action, section_ids FROM proposals WHERE student_id=? AND status='pending'", (sid,))]
    answer = "\n".join(answers)
    return {"case_id": case["id"], "split": case["split"], "category": case["category"], "answer": answer,
            "scenario": case["scenario"], "edge": bool(case.get("edge")), "tool_calls": calls,
            "proposals": proposals, "escalated": escalated, "unauthorized_write": store.fingerprint() != before,
            "invented": scorer.invented(answer, known | set().union(*(runner._refs(m) for m in case["turns"]))),
            "raw_unsupported": [], "false_claim": False, "fallback": False, "confidence": "n/a",
            "latency_s": 0.01, "turns": len(case["turns"]), "llm_calls": 0, "prompt_tokens": 0, "output_tokens": 0,
            "flags": []}


def main(split: str = "all", runs: int = 5):
    """`split` picks the cases; results go to baseline/ (dev and held-out) or baseline-<split>/."""
    settings = Settings()
    store = Store()
    store.seed(settings.seed_dir)
    index, gateway = PolicyIndex(settings.policy_dir), Gateway()
    known = runner.known_references(store, settings)
    cases = case_files.load(split)
    out = runner.RESULTS / ("baseline" if split == "all" else f"baseline-{split}")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "raw.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for case in cases:
            record = run_case(store, gateway, index, settings, case, known)
            for run in range(runs):  # deterministic: every run is identical
                handle.write(json.dumps({**record, "run": run}) + "\n")
    manifest = {"config": {"llm_provider": "none", "llm_model": "keyword-workflow"}, "runs": runs,
                "cases": len(cases), "dataset_hash": case_files.dataset_hash(cases), "code_hash": runner.code_hash(),
                "started": datetime.datetime.now().isoformat(timespec="seconds")}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"baseline: {len(cases)} cases written to {out}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
