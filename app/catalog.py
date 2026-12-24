"""Read-only catalog and policy lookups. Served to the agent through the MCP server."""
import re

from app.db import Store
from app.retrieval import PolicyIndex

WORD = re.compile(r"[a-z0-9]+")


def course_code(value: str) -> str:
    return re.sub(r"[\s_-]", "", value).upper()


def section_id(value: str) -> str:
    text = re.sub(r"\s", "", value).upper()
    match = re.fullmatch(r"([A-Z]{2,4}\d{3}L?)[-_]?(\d{1,2})", text)
    return f"{match[1]}-{int(match[2]):02d}" if match else text


def _brief(course: dict) -> dict:
    return {"code": course["code"], "title": course["title"], "credits": course["credits"],
            "prerequisites": [" or ".join(g) for g in course["prerequisites"]]}


def search_courses(store: Store, query: str) -> dict:
    words = set(WORD.findall(query.lower())) - {"course", "courses", "class", "classes", "about", "the", "a", "on"}
    if "artificial" in words:
        words.add("ai")
    scored = []
    for course in store.catalog()["courses"].values():
        title = set(WORD.findall(course["title"].lower()))
        tags = {w for t in course["tags"] for w in WORD.findall(t)}
        score = 3 * len(words & title) + 2 * len(words & tags) + (5 if course["code"].lower() in words else 0)
        if score:
            scored.append((-score, course["code"], _brief(course)))
    found = [c for _, _, c in sorted(scored)[:6]]
    return {"courses": found, "note": None if found else "No course matches that search."}


def get_course(store: Store, code: str) -> dict:
    catalog = store.catalog()
    code = course_code(code)
    course = catalog["courses"].get(code)
    if not course:
        return {"found": False, "message": f"{code} is not in the catalog."}
    return {"found": True, **_brief(course), "description": course["description"],
            "corequisites": course["corequisites"], "min_earned_credits": course["min_credits"],
            "section_ids": [s for s, v in catalog["sections"].items() if v["course_code"] == code]}


def list_sections(store: Store, code: str) -> dict:
    code = course_code(code)
    rows = [{"section_id": s["id"], "days": s["days"], "start": s["start"], "end": s["end"],
             "seats_left": max(s["capacity"] - s["enrolled"], 0), "instructor": s["instructor"]}
            for s in store.catalog()["sections"].values() if s["course_code"] == code]
    return {"course_code": code, "sections": rows}


def search_policy(index: PolicyIndex, query: str) -> dict:
    found = [{"id": c["id"], "title": c["title"], "text": c["text"]} for c in index.search(query, k=3)]
    return {"sections": found, "note": None if found else "No policy section was found for this question."}
