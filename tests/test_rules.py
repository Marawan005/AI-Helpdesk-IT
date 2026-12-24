import importlib.util
import json
from datetime import date, timedelta

import pytest
from conftest import ROOT, TODAY

from app import planner, rules


def codes(result):
    return {i["code"] for i in result["issues"]}


def student(store, sid="S001", **changes):
    if changes:
        store.update_student(sid, **changes)
    return store.student(sid)


def done(*courses, grade="B"):
    return [{"course": c, "grade": grade} for c in courses]


def test_generator_is_deterministic_and_matches_committed_seed():
    spec = importlib.util.spec_from_file_location("gen", ROOT / "data" / "generate.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    catalog, students = gen.generate()
    assert (catalog, students) == gen.generate()
    seed = ROOT / "data" / "seed"
    assert json.loads((seed / "students.json").read_text()) == json.loads(json.dumps(students))
    assert json.loads((seed / "catalog.json").read_text()) == json.loads(json.dumps(catalog))


def test_every_seeded_schedule_respects_the_rules(store, catalog):
    for n in range(1, 31):
        s = store.student(f"S{n:03d}")
        assert rules.load(s["enrolled"], catalog) <= rules.credit_limit(s), s["id"]
        for i, a in enumerate(s["enrolled"]):
            for b in s["enrolled"][:i]:
                assert not rules.overlaps(catalog["sections"][a], catalog["sections"][b]), s["id"]


@pytest.mark.parametrize("grade,ok", [("C", True), ("D", False), ("F", False), ("TR", True)])
def test_prerequisite_needs_grade_c(store, catalog, grade, ok):
    s = student(store, completed=done("CS101", grade=grade), enrolled=[])
    issues = {i.code for i in rules.eligibility(s, "CS102", catalog)}
    assert ("PREREQUISITE_MISSING" not in issues) is ok


def test_either_prerequisite_of_a_group_is_enough(store, catalog):
    s = student(store, completed=done("MATH101"), enrolled=[])
    assert rules.eligibility(s, "MATH201", catalog) == []


def test_corequisite_needs_both_sections_together(store, catalog):
    s = student(store, completed=done("CS101", "CS102", "CS201", "MATH201", "STAT201"), enrolled=[])
    assert "COREQUISITE_MISSING" in codes(rules.check_register(s, ["CS320-01"], catalog, TODAY))
    assert rules.check_register(s, ["CS320-01", "CS320L-01"], catalog, TODAY)["ok"]


def test_time_conflict(store, catalog):
    s = student(store, completed=done("CS101", "CS102", "CS201", "MATH205"), enrolled=["MATH201-01"])
    assert "TIME_CONFLICT" in codes(rules.check_register(s, ["CS301-01"], catalog, TODAY))
    assert rules.check_register(s, ["CS301-02"], catalog, TODAY)["ok"]


@pytest.mark.parametrize("standing,enrolled,ok", [
    ("good", ["CS101-01", "ENG101-01"], True),
    ("probation", ["CS101-01", "HUM101-01", "PSY101-01"], False),
])
def test_credit_limit(store, catalog, standing, enrolled, ok):
    s = student(store, completed=[], enrolled=enrolled, standing=standing)
    section = "ECO101-01"
    if any(rules.overlaps(catalog["sections"][section], catalog["sections"][e]) for e in enrolled):
        section = next(i for i, v in catalog["sections"].items() if v["course_code"] == "BUS101"
                       and not any(rules.overlaps(v, catalog["sections"][e]) for e in enrolled))
    result = rules.check_register(s, [section], catalog, TODAY)
    assert ("CREDIT_LIMIT" not in codes(result)) is ok


def test_holds_block_registration_but_not_drop(store, catalog):
    s = store.student("S004")
    assert "HOLD" in codes(rules.check_register(s, ["HUM101-01"], catalog, TODAY))
    assert "HOLD" not in codes(rules.check_drop(s, s["enrolled"][:1], catalog, TODAY))


def test_full_section_and_waitlist(store, catalog):
    s = student(store, completed=done("CS101", "CS102"), enrolled=[])
    assert "SECTION_FULL" in codes(rules.check_register(s, ["CS230-01"], catalog, TODAY))
    assert rules.check_register(s, ["CS230-01"], catalog, TODAY, waitlist=True)["ok"]
    assert "NOT_FULL" in codes(rules.check_register(s, ["CS230-02"], catalog, TODAY, waitlist=True))


@pytest.mark.parametrize("day,expected", [
    (rules.ADD_DROP_ENDS, "NO_RECORD"),
    (rules.ADD_DROP_ENDS + timedelta(days=1), "W_GRADE"),
    (rules.WITHDRAWAL_ENDS, "W_GRADE"),
])
def test_drop_consequences_by_date(store, catalog, day, expected):
    s = store.student("S001")
    result = rules.check_drop(s, ["CS301-01"], catalog, day)
    assert result["ok"] and expected in {w["code"] for w in result["warnings"]}


def test_drop_after_deadline_and_not_enrolled(store, catalog):
    s = store.student("S001")
    late = rules.WITHDRAWAL_ENDS + timedelta(days=1)
    assert "WITHDRAWAL_DEADLINE" in codes(rules.check_drop(s, ["CS301-01"], catalog, late))
    assert "NOT_ENROLLED" in codes(rules.check_drop(s, ["CS101-01"], catalog, TODAY))


def test_window_closed(store, catalog):
    s = store.student("S006")
    assert "WINDOW_CLOSED" in codes(rules.check_register(s, ["ENG101-01"], catalog, date(2027, 2, 15)))


def test_every_issue_cites_an_existing_policy():
    import re
    text = (ROOT / "app" / "rules.py").read_text() + (ROOT / "app" / "planner.py").read_text()
    cited = set(re.findall(r'"([A-Z]{3}-\d+\.\d+)"', text))
    written = set()
    for path in (ROOT / "data" / "policies").glob("*.md"):
        written |= set(re.findall(r"^## \[([A-Z]{3}-\d+\.\d+)\]", path.read_text(encoding="utf-8"), re.M))
    assert cited and cited <= written, cited - written


@pytest.mark.parametrize("sid", [f"S{n:03d}" for n in range(1, 31)])
def test_plans_always_pass_the_rules(store, catalog, sid):
    s = store.student(sid)
    plan = planner.build_plan(s, catalog, TODAY, 15, excluded_days=["Friday"], interests=["AI"])
    added = [a["section_id"] for a in plan["add"]]
    if added:
        assert rules.check_register(s, added, catalog, TODAY)["ok"]
        assert not any("Fri" in catalog["sections"][a]["days"] for a in added)
