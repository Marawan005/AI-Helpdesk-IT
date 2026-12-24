"""Deterministic academic rules. The language model never decides any of this.

Each problem carries the id of the policy section that states the rule.
"""
from dataclasses import asdict, dataclass
from datetime import date

TERM = "Spring 2027"
REGISTRATION_OPENS = date(2026, 11, 30)
TERM_STARTS = date(2027, 1, 18)
ADD_DROP_ENDS = date(2027, 1, 29)
WITHDRAWAL_ENDS = date(2027, 3, 26)
MAX_CREDITS = 18
PROBATION_CREDITS = 12
FULL_TIME_CREDITS = 12
MAX_WAITLISTS = 3
PASSING = {"A", "B", "C", "TR"}


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    policy: str


def result(issues: list[Issue], warnings: list[Issue] = ()) -> dict:
    return {"ok": not issues, "issues": [asdict(i) for i in issues], "warnings": [asdict(w) for w in warnings]}


def passed(student: dict) -> set[str]:
    return {c["course"] for c in student["completed"] if c["grade"] in PASSING}


def earned_credits(student: dict, catalog: dict) -> int:
    courses = catalog["courses"]
    return sum(courses[c]["credits"] for c in passed(student)) + student.get("transfer_credits", 0)


def credit_limit(student: dict) -> int:
    return PROBATION_CREDITS if student["standing"] == "probation" else MAX_CREDITS


def load(section_ids: list[str], catalog: dict) -> int:
    return sum(catalog["courses"][catalog["sections"][s]["course_code"]]["credits"] for s in section_ids)


def overlaps(a: dict, b: dict) -> bool:
    return bool(set(a["days"]) & set(b["days"])) and a["start"] < b["end"] and b["start"] < a["end"]


def courses_of(section_ids: list[str], catalog: dict) -> set[str]:
    return {catalog["sections"][s]["course_code"] for s in section_ids}


def eligibility(student: dict, course_code: str, catalog: dict, concurrent: set[str] = frozenset()) -> list[Issue]:
    """Why the student may not take this course next term (empty list: eligible)."""
    course = catalog["courses"].get(course_code)
    if course is None:
        return [Issue("UNKNOWN_COURSE", f"{course_code} is not in the catalog.", "REG-2.1")]
    done, issues = passed(student), []
    if course_code in done:
        issues.append(Issue("ALREADY_PASSED", f"You already passed {course_code}.", "PRE-4.1"))
    if course_code in courses_of(student["enrolled"], catalog):
        issues.append(Issue("ALREADY_ENROLLED", f"You are already registered for {course_code}.", "SCH-2.1"))
    for group in course["prerequisites"]:
        if not done & set(group):
            issues.append(Issue("PREREQUISITE_MISSING",
                                f"{course_code} requires {' or '.join(group)} passed with grade C or better.",
                                "PRE-1.1"))
    have = done | courses_of(student["enrolled"], catalog) | set(concurrent)
    for coreq in course["corequisites"]:
        if coreq not in have:
            issues.append(Issue("COREQUISITE_MISSING",
                                f"{course_code} must be taken together with {coreq}.", "PRE-2.1"))
    if earned_credits(student, catalog) < course["min_credits"]:
        issues.append(Issue("CREDITS_REQUIRED",
                            f"{course_code} requires {course['min_credits']} earned credits.", "CAP-1.1"))
    return issues


def _unknown(section_ids: list[str], catalog: dict) -> list[Issue]:
    return [Issue("UNKNOWN_SECTION", f"Section {s} does not exist.", "REG-2.1")
            for s in section_ids if s not in catalog["sections"]]


def _window(today: date) -> list[Issue]:
    if REGISTRATION_OPENS <= today <= ADD_DROP_ENDS:
        return []
    return [Issue("WINDOW_CLOSED", f"Registration for {TERM} is open from {REGISTRATION_OPENS} "
                  f"to {ADD_DROP_ENDS}; today is {today}.", "REG-1.1")]


def check_register(student: dict, section_ids: list[str], catalog: dict, today: date,
                   waitlist: bool = False) -> dict:
    """May these sections be added (or waitlisted) together, on top of the current schedule?"""
    issues = _unknown(section_ids, catalog) or _window(today)
    if issues:
        return result(issues)
    sections = catalog["sections"]
    for hold in student["holds"]:
        policy = "HLD-1.1" if hold == "financial" else "HLD-2.1"
        office = "the Bursar" if hold == "financial" else "an academic advisor"
        issues.append(Issue("HOLD", f"A {hold} hold blocks registration. Contact {office}.", policy))
    new_courses = courses_of(section_ids, catalog)
    if len(new_courses) != len(section_ids):
        issues.append(Issue("DUPLICATE_COURSE", "Two sections of the same course were selected.", "SCH-2.1"))
    for section_id in section_ids:
        code = sections[section_id]["course_code"]
        issues += eligibility(student, code, catalog, concurrent=new_courses)
    for i, section_id in enumerate(section_ids):
        for other in student["enrolled"] + section_ids[:i]:
            if overlaps(sections[section_id], sections[other]):
                issues.append(Issue("TIME_CONFLICT", f"{section_id} overlaps with {other}.", "SCH-1.1"))
    if waitlist:
        # A lecture and its lab wait together as long as one of them is full.
        if all(sections[s]["enrolled"] < sections[s]["capacity"] for s in section_ids):
            issues.append(Issue("NOT_FULL", f"{', '.join(section_ids)} still has seats; register instead.",
                                "REG-5.1"))
        if len(student.get("waitlisted", [])) + len(section_ids) > MAX_WAITLISTS:
            issues.append(Issue("WAITLIST_LIMIT", f"At most {MAX_WAITLISTS} waitlists.", "REG-5.2"))
    else:
        issues += [Issue("SECTION_FULL", f"{s} is full; you may join its waitlist.", "REG-5.1")
                   for s in section_ids if sections[s]["enrolled"] >= sections[s]["capacity"]]
    total = load(student["enrolled"] + section_ids, catalog)
    if total > credit_limit(student):
        policy = "CRD-3.1" if student["standing"] == "probation" else "CRD-1.1"
        more = ("Overloads are not available on probation." if student["standing"] == "probation"
                else "More needs advisor approval.")
        issues.append(Issue("CREDIT_LIMIT", f"This would make {total} credits; your limit is "
                            f"{credit_limit(student)}. {more}", policy))
    return result(issues)


def check_drop(student: dict, section_ids: list[str], catalog: dict, today: date) -> dict:
    """May these sections be dropped, and what are the consequences?"""
    issues = _unknown(section_ids, catalog)
    if issues:
        return result(issues)
    held = student["enrolled"] + student.get("waitlisted", [])
    issues = [Issue("NOT_ENROLLED", f"You are not registered for {s}.", "REG-3.1")
              for s in section_ids if s not in held]
    if today > WITHDRAWAL_ENDS:
        issues.append(Issue("WITHDRAWAL_DEADLINE", f"The withdrawal deadline was {WITHDRAWAL_ENDS}.", "REG-4.2"))
    dropped = courses_of(section_ids, catalog)
    remaining = [s for s in student["enrolled"] if s not in section_ids]
    for section_id in remaining:
        code = catalog["sections"][section_id]["course_code"]
        lost = dropped & set(catalog["courses"][code]["corequisites"])
        if lost:
            issues.append(Issue("COREQUISITE_MISSING",
                                f"{code} requires {', '.join(sorted(lost))}; drop them together.", "PRE-2.1"))
    warnings = []
    if set(section_ids) & set(student["enrolled"]):
        if today <= ADD_DROP_ENDS:
            warnings.append(Issue("NO_RECORD", "Dropped in add/drop: nothing appears on the transcript.", "REG-3.1"))
        else:
            warnings.append(Issue("W_GRADE", "A grade of W will appear on the transcript.", "REG-4.1"))
        if load(remaining, catalog) < FULL_TIME_CREDITS <= load(student["enrolled"], catalog):
            warnings.append(Issue("PART_TIME", f"You would fall below {FULL_TIME_CREDITS} credits and become "
                                  "part-time, which can affect financial aid.", "CRD-2.1"))
    return result(issues, warnings)


def check_action(action: str, student: dict, section_ids: list[str], catalog: dict, today: date) -> dict:
    if action == "drop":
        return check_drop(student, section_ids, catalog, today)
    return check_register(student, section_ids, catalog, today, waitlist=action == "waitlist")
