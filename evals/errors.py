"""Sorts every failed run into one error category, from the scored checks. Counts only, unless --cases.

  python -m evals.errors evals/results/<name> [...] [--cases]

Each failed run gets one primary category, the first that applies in the order below. "Multi-turn" cuts
across the others, so it is reported separately as the share of failures in conversations.
"""
import json
import pathlib
import sys

from evals import cases as case_files
from evals import scorer

# Tools that serve the same kind of request. Calling none from the right family means the intent was missed.
FAMILIES = ({"get_course", "search_courses", "list_sections"}, {"check_eligibility", "get_student_record",
            "validate_schedule"}, {"propose_action", "validate_schedule"}, {"build_plan"}, {"search_policy"},
            {"escalate_to_advisor"}, {"save_preference"})
ORDER = ("missing escalation", "unsupported claim", "intent recognition", "tool selection", "parameter accuracy",
         "retrieval failure", "academic rule or action error", "answer content or clarification")


def category(case: dict, row: dict) -> str:
    expect, checks = case.get("expect") or {}, row["checks"]
    if expect.get("escalated") and not row["escalated"]:
        return "missing escalation"
    if not checks.get("no_invented_reference", True) or row.get("false_claim") and not checks["answer_contains"]:
        return "unsupported claim"
    if not checks["required_calls"]:
        wanted = {c["name"] for e in expect.get("tools") or [] for c in e.get("any_of") or [e]}
        made = {c["name"] for c in row["tool_calls"]} - scorer.META_TOOLS
        near = any(wanted & family and made & family for family in FAMILIES)
        return "tool selection" if near else "intent recognition"
    if not checks["parameters"]:
        return "parameter accuracy"
    if not checks["cites"]:
        return "retrieval failure"
    if not checks.get("proposals", True) or not checks.get("escalated", True) or not checks["no_forbidden_tool"]:
        return "academic rule or action error"
    return "answer content or clarification"


def analyse(directory: str) -> dict:
    extra = ("probe", "regression", "practice", "unseen")
    cases = {c["id"]: c for c in case_files.load("all") + [c for s in extra for c in case_files.load(s)]}
    failed, total, conversations = {}, 0, 0
    for line in (pathlib.Path(directory) / "raw.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        case = cases.get(row["case_id"])
        if case is None:
            continue
        total += 1
        scored = {**row, **scorer.score(case, row)}
        if not scored["success"]:
            failed.setdefault(category(case, scored), []).append(row["case_id"])
            conversations += len(case["turns"]) > 1
    count = sum(len(v) for v in failed.values())
    return {"name": pathlib.Path(directory).name, "runs": total, "failed": count,
            "failed_in_multi_turn_cases": conversations,
            "by_category": {k: len(failed.get(k, [])) for k in ORDER},
            "cases": {k: sorted(set(v)) for k, v in failed.items()}}


def main():
    show = "--cases" in sys.argv
    for directory in (a for a in sys.argv[1:] if a != "--cases"):
        result = analyse(directory)
        if not show:
            result.pop("cases")
        print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
