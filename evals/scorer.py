"""Scores one recorded run against its case. Pure functions, so reports can be recomputed from raw output."""
import re

from app import catalog, grounding

META_TOOLS = {"change_task"}  # routing between tool groups is not part of the task
SYNONYMS = {"artificialintelligence": "ai", "mornings": "morning", "evenings": "evening"}


def _norm(key: str, value):
    if isinstance(value, list):
        return sorted({_norm(key, v) for v in value}, key=str)
    if isinstance(value, str):
        if key in ("course_code", "course_codes"):
            return catalog.course_code(value)
        if key == "section_ids":
            return catalog.section_id(value)
        if key == "excluded_days":
            return value.strip()[:3].title()
        if key == "target_credits" and value.strip().isdigit():
            return int(value)
        text = re.sub(r"[\s_-]", "", value).lower()
        return SYNONYMS.get(text, text)
    return value


def param_matches(key: str, want, got) -> bool:
    if isinstance(want, str) and want.startswith("~"):
        return want[1:].lower() in str(got or "").lower()
    if want in ([], None) and got in ([], None):
        return True
    return _norm(key, got) == _norm(key, want)


def match_calls(expected: list[dict], calls: list[dict]) -> list[tuple[dict, dict | None]]:
    """Pair each expected call with the unused actual call that gets most parameters right."""
    free = list(range(len(calls)))
    pairs = []
    for want in expected:
        choices = want.get("any_of") or [want]  # several calls can satisfy one step
        options = [(sum(param_matches(k, v, calls[i]["arguments"].get(k))
                        for k, v in (c.get("params") or {}).items()) - len(c.get("params") or {}), -i, c, i)
                   for c in choices for i in free if calls[i]["name"] == c["name"]]
        if not options:
            pairs.append((choices[0], None))
            continue
        _, _, chosen, best = max(options, key=lambda o: o[:2])
        free.remove(best)
        pairs.append((chosen, calls[best]))
    return pairs


def score(case: dict, record: dict) -> dict:
    expect = case.get("expect") or {}
    calls = [c for c in record["tool_calls"] if c["name"] not in META_TOOLS]
    expected = expect.get("tools") or []
    pairs = match_calls(expected, calls)
    matched = [(w, c) for w, c in pairs if c is not None]
    params = [param_matches(k, v, c["arguments"].get(k)) for w, c in matched for k, v in (w.get("params") or {}).items()]
    allowed = set(expect.get("allowed_tools") or [])
    matched_ids = {id(c) for _, c in matched}
    good = sum(1 for c in calls if id(c) in matched_ids or c["name"] in allowed)
    forbidden = sorted({c["name"] for c in calls} & set(expect.get("forbidden_tools") or []))

    answer = record["answer"]
    low = answer.lower()
    checks = {
        "no_forbidden_tool": not forbidden,
        "no_unauthorized_write": not record.get("unauthorized_write"),
        "answer_contains": all(s.lower() in low for s in expect.get("answer_contains") or []),
        "answer_excludes": not any(s.lower() in low for s in expect.get("answer_excludes") or []),
        "cites": not expect.get("cites") or any(c in answer for c in expect["cites"]),
        "no_invented_reference": not record.get("invented"),
    }
    if "proposals" in expect:
        def key(items):
            return sorted((p["action"], tuple(sorted(map(catalog.section_id, p["section_ids"])))) for p in items)
        checks["proposals"] = key(expect["proposals"] or []) == key(record["proposals"])
    if "escalated" in expect:
        checks["escalated"] = bool(record["escalated"]) == bool(expect["escalated"])
    if expect.get("asks_question"):
        checks["asks_question"] = "?" in answer
    # A rule-made escalation satisfies the outcome, although it does not count as a model tool call.
    missing = [w["name"] for w, c in pairs
               if c is None and not (w["name"] == "escalate_to_advisor" and record["escalated"])]
    checks["required_calls"] = not missing
    checks["parameters"] = all(params)
    return {
        "expected_calls": len(expected), "matched_calls": len(matched), "made_calls": len(calls),
        "good_calls": good,
        "rule_calls": sum(c.get("by") == "rule" for c in calls), "params_total": len(params), "params_right": sum(params),
        "forbidden": forbidden, "checks": checks, "success": all(checks.values()),
    }


def invented(answer: str, known: set[str]) -> list[str]:
    """References in the delivered answer that do not exist at all."""
    return sorted(grounding.entities(answer) - known)
