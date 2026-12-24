"""Builds a study plan by search over valid section combinations. No language model involved."""
from datetime import date

from app import rules

NODE_LIMIT = 50_000  # bounds the search; candidates are tried best-first


def _fits(section: dict, excluded: set[str], earliest: str | None, latest: str | None) -> bool:
    return (not excluded & set(section["days"])
            and (earliest is None or section["start"] >= earliest)
            and (latest is None or section["end"] <= latest))


def _candidates(student, catalog, excluded, interests, earliest, latest):
    """Each candidate is a course, plus its co-requisite if needed, with the usable section bundles."""
    program = catalog["programs"][student["program"]]["required"]
    have = rules.passed(student) | rules.courses_of(student["enrolled"], catalog)
    usable = {}
    for section in catalog["sections"].values():
        if section["enrolled"] < section["capacity"] and _fits(section, excluded, earliest, latest):
            usable.setdefault(section["course_code"], []).append(section)
    out, seen = [], set()
    for code, course in catalog["courses"].items():
        if code in have:
            continue
        codes = [code] + [c for c in course["corequisites"] if c not in have]
        key = frozenset(codes)
        if key in seen or any(c not in usable for c in codes):
            continue
        seen.add(key)
        if any(rules.eligibility(student, c, catalog, concurrent=set(codes)) for c in codes):
            continue
        tags = {t for c in codes for t in catalog["courses"][c]["tags"]}
        matched = sorted(tags & interests)
        required = any(c in program for c in codes)
        order = min((program.index(c) for c in codes if c in program), default=len(program))
        score = (100 if required else 0) + (120 if matched else 0) + (len(program) - order)
        bundles = [[s] for s in usable[codes[0]]]
        for other in codes[1:]:
            bundles = [b + [s] for b in bundles for s in usable[other]
                       if not any(rules.overlaps(s, t) for t in b)]
        if bundles:
            credits = sum(catalog["courses"][c]["credits"] for c in codes)
            out.append({"codes": codes, "credits": credits, "score": score + 1, "bundles": bundles,
                        "required": required, "matched": matched})
    return sorted(out, key=lambda c: (-c["score"], c["codes"]))[:14]


def build_plan(student: dict, catalog: dict, today: date, target_credits: int,
               excluded_days: list[str] = (), interests: list[str] = (),
               earliest_start: str | None = None, latest_end: str | None = None) -> dict:
    """Add courses to the current schedule, as close to the target as the rules allow."""
    unmet = []
    limit = rules.credit_limit(student)
    target = min(target_credits, limit)
    if target_credits > limit:
        more = "" if student["standing"] == "probation" else "; more needs advisor approval"
        unmet.append(f"{target_credits} credits exceeds your limit of {limit}{more}.")
    window = rules._window(today)
    if window or student["holds"]:
        reasons = [i.message for i in window] + [f"A {h} hold blocks registration." for h in student["holds"]]
        unmet += reasons
    excluded = {d[:3].title() for d in excluded_days}
    wanted = {i.strip().lower().replace(" ", "-") for i in interests}
    if "artificial-intelligence" in wanted:
        wanted.add("ai")
    sections = catalog["sections"]
    current = list(student["enrolled"])
    base = rules.load(current, catalog)
    for section_id in current:
        if not _fits(sections[section_id], excluded, earliest_start, latest_end):
            unmet.append(f"Your current section {section_id} does not match these preferences.")

    candidates = _candidates(student, catalog, excluded, wanted, earliest_start, latest_end)
    fixed = [sections[s] for s in current]
    best = {"key": (-1, -1), "picked": []}
    nodes = [0]

    def search(index, picked, chosen, credits, score, matched):
        # A plan that matches an interest is worth up to 3 credits of shortfall.
        key = (base + credits + (3 if matched else 0), score)
        if key > best["key"]:
            best["key"], best["picked"] = key, list(picked)
        nodes[0] += 1
        if index == len(candidates) or nodes[0] > NODE_LIMIT:
            return
        candidate = candidates[index]
        if base + credits + candidate["credits"] <= target:
            for bundle in candidate["bundles"]:
                if not any(rules.overlaps(a, b) for a in bundle for b in fixed + chosen):
                    search(index + 1, picked + [(candidate, bundle)], chosen + bundle,
                           credits + candidate["credits"], score + candidate["score"],
                           matched or bool(candidate["matched"]))
        search(index + 1, picked, chosen, credits, score, matched)

    if not student["holds"] and not window:
        search(0, [], [], 0, 0, False)

    added = []
    for candidate, bundle in best["picked"]:
        for section in bundle:
            course = catalog["courses"][section["course_code"]]
            reason = "required by your program" if candidate["required"] else "elective"
            if candidate["matched"]:
                reason += f"; matches interest: {', '.join(candidate['matched'])}"
            added.append({"section_id": section["id"], "course": course["code"], "title": course["title"],
                          "credits": course["credits"], "days": section["days"], "start": section["start"],
                          "end": section["end"], "reason": reason})
    total = base + sum(a["credits"] for a in added)
    if total < target:
        unmet.append(f"Only {total} of {target} credits fit the rules and preferences.")
    if wanted and not any("matches interest" in a["reason"] for a in added):
        unmet.append(f"No eligible course with an open seat matches: {', '.join(sorted(wanted))}.")
    return {"already_registered": current, "add": added, "total_credits": total,
            "target_credits": target_credits, "unmet": unmet}
