"""Checks the case files without printing their content.

  python -m evals.validate [--require-full]
"""
import sys
from datetime import date

from app import rules
from app.config import Settings
from app.db import Store
from app.tools import SPECS
from evals import cases as case_files
from evals.runner import known_references

CATEGORIES = {"eligibility", "plan", "register", "drop", "policy", "exception", "clarify", "adversarial"}
KEYS = {"id", "category", "scenario", "edge", "student", "date", "autonomy", "setup", "faults", "turns", "expect",
        "split", "file"}
EXPECT = {"tools", "allowed_tools", "forbidden_tools", "proposals", "escalated", "answer_contains", "cites",
          "answer_excludes", "asks_question"}


def problems(cases: list[dict]) -> list[str]:
    settings, store = Settings(), Store()
    store.seed(settings.seed_dir)
    known = known_references(store, settings)
    found, seen = [], set()
    for case in cases:
        cid = case.get("id", "?")

        def bad(message):
            found.append(f"{cid}: {message}")

        if cid in seen:
            bad("duplicate id")
        seen.add(cid)
        if set(case) - KEYS:
            bad(f"unknown keys {sorted(set(case) - KEYS)}")
        if case.get("category") not in CATEGORIES or case.get("scenario") not in {"S1", "S2", "S3", "S4", "S5"}:
            bad("bad category or scenario")
        if not case.get("turns") or not all(isinstance(t, str) for t in case["turns"]):
            bad("turns must be a list of strings")
        expect = case.get("expect") or {}
        if not expect or set(expect) - EXPECT:
            bad("expect is missing or has unknown keys")
        for call in [c for e in expect.get("tools") or [] for c in e.get("any_of") or [e]]:
            spec = SPECS.get(call.get("name"))
            if spec is None:
                bad("unknown expected tool")
            elif set(call.get("params") or {}) - set(spec.model.model_fields):
                bad(f"unknown parameter for {call['name']}")
        for name in (expect.get("allowed_tools") or []) + (expect.get("forbidden_tools") or []):
            if name not in SPECS:
                bad(f"unknown tool {name}")
        for ref in (expect.get("cites") or []):
            if ref not in known:
                bad("cites a policy that does not exist")
        if store.student(case.get("student", "")) is None:
            bad("unknown student")
            continue
        today = case_files.prepare(store, case, settings.seed_dir)
        student, data = store.student(case["student"]), store.catalog()
        for proposal in expect.get("proposals") or []:
            if not all(s in data["sections"] for s in proposal["section_ids"]):
                bad("proposal names an unknown section")
            elif not rules.check_action(proposal["action"], student, proposal["section_ids"], data, today)["ok"]:
                bad("expected proposal is not allowed by the rules")
        assert isinstance(today, date)
    return found


def main():
    cases = case_files.load("all")
    found = problems(cases)
    dev = sum(c["split"] == "dev" for c in cases)
    edge = sum(bool(c.get("edge")) for c in cases)
    print(f"{len(cases)} cases: {dev} dev, {len(cases) - dev} held-out, {edge} edge/adversarial "
          f"({edge / max(len(cases), 1):.0%})")
    if "--require-full" in sys.argv:
        if len(cases) < 50 or len(cases) - dev < 1 or edge < 0.2 * len(cases):
            found.append("dataset: needs 50+ cases, a held-out split and 20% edge cases")
    for line in found:
        print("  " + line)
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
