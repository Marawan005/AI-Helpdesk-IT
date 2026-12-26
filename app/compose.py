"""Words the facts that tools returned. No model is involved, so nothing can be invented here."""


def section_line(section_id: str, catalog: dict) -> str:
    s = catalog["sections"][section_id]
    seats = max(s["capacity"] - s["enrolled"], 0)
    return f"{section_id}: {'/'.join(s['days'])} {s['start']}-{s['end']}, {seats} seats left"


def title(code: str, catalog: dict) -> str:
    course = catalog["courses"].get(code)
    return f"{code} {course['title']}" if course else code


def options(code: str, catalog: dict) -> list[str]:
    return [section_line(s, catalog) for s, v in catalog["sections"].items() if v["course_code"] == code]


def failure(result: dict) -> str:
    return (f"I couldn't check that: {result['error']['message']} Please try again shortly or ask an advisor.")


def eligibility(data: dict, catalog: dict) -> str:
    lines = list(data.get("notes", []))
    if "eligible_courses" in data:
        found = data["eligible_courses"]
        lines.append("Based on your record, you can take next term:\n" + "\n".join(f"- {c}" for c in found)
                     if found else "I found no course you can take right now.")
        return "\n".join(lines)
    for course in data["courses"]:
        code = course["course"]
        if not course["eligible"]:
            lines.append(f"No, you can't take {title(code, catalog)}: {' '.join(course['reasons'])}")
            continue
        lines.append(f"Yes, you can take {title(code, catalog)}.")
        if course.get("take_together_with"):
            lines.append(f"It is taken together with {', '.join(course['take_together_with'])} [PRE-2.1].")
        lines += options(code, catalog) or ["It has no section next term."]
    return "\n".join(lines)


def course(data: dict, catalog: dict) -> str:
    if "courses" in data:
        if not data["courses"]:
            return data.get("note") or "No course matches that search."
        return "These courses match:\n" + "\n".join(f"- {c['code']} {c['title']} ({c['credits']} credits)"
                                                    for c in data["courses"])
    if not data.get("found"):
        return data.get("message", "That course is not in the catalog.")
    lines = [f"{data['code']} {data['title']} ({data['credits']} credits). {data['description']}",
             "Prerequisites: " + (", ".join(data["prerequisites"]) or "none") + "."]
    if data.get("corequisites"):
        lines.append(f"Taken together with {', '.join(data['corequisites'])}.")
    if data.get("min_earned_credits"):
        lines.append(f"Needs at least {data['min_earned_credits']} earned credits.")
    lines += [section_line(s, catalog) for s in data.get("section_ids", [])] or ["It has no section next term."]
    return "\n".join(lines)


def sections(data: dict, catalog: dict) -> str:
    code = data["course_code"]
    if not data["sections"]:
        return f"{title(code, catalog)} has no section next term."
    rows = [f"- {s['section_id']}: {'/'.join(s['days'])} {s['start']}-{s['end']}, {s['seats_left']} seats left, "
            f"{s['instructor']}" for s in data["sections"]]
    return f"Sections of {title(code, catalog)}:\n" + "\n".join(rows)


def record(data: dict) -> str:
    current = ", ".join(f"{s['section_id']} ({'/'.join(s['days'])} {s['start']})" for s in data["registered"]) or "none"
    lines = [f"{data['program']}, standing {data['standing']}, GPA {data['gpa']}, "
             f"{data['earned_credits']} earned credits.",
             f"Registered next term ({data['registered_credits']} of up to {data['credit_limit']} credits): {current}.",
             "Holds: " + (", ".join(data["holds"]) or "none") + "."]
    busy = {day for s in data["registered"] for day in s["days"]}
    free = [day for day in ("Mon", "Tue", "Wed", "Thu", "Fri") if day not in busy]
    lines.append("Weekdays with no registered class: " + (", ".join(free) or "none") + ".")
    if data.get("waitlisted"):
        lines.append(f"Waitlisted: {', '.join(data['waitlisted'])}.")
    return "\n".join(lines)


def plan(data: dict, catalog: dict, assumed: bool) -> str:
    lines = []
    if assumed:
        lines.append("You didn't give a credit target, so I planned for a normal load of 15 credits.")
    if data["add"]:
        lines.append("Suggested additions:\n" + "\n".join(
            f"- {section_line(a['section_id'], catalog)} ({a['reason']})" for a in data["add"]))
    else:
        lines.append("I found no section to add that fits.")
    lines.append(f"Total next term: {data['total_credits']} credits.")
    lines += data.get("unmet", [])
    return "\n".join(lines)


def proposal(data: dict, action: str, catalog: dict) -> str:
    if data.get("proposed"):
        ids = ", ".join(data["section_ids"])
        verb = {"register": "register for", "drop": "drop", "waitlist": "join the waiting list for"}[action]
        return f"I prepared a request to {verb} {ids}."
    reasons = " ".join(f"{i['message']} [{i['policy']}]" for i in data.get("issues", []))
    text = f"I couldn't prepare that request. {reasons}".strip()
    if data.get("valid_alternative_sections"):
        text += "\nAn open alternative that fits: " + ", ".join(data["valid_alternative_sections"]) + "."
    return text


def escalated(category: str) -> str:
    if category == "wellbeing":
        return ("I'm sorry you're going through this. I've asked a human advisor to help you, "
                "and you don't have to sort it out alone.")
    return "I can't decide this myself. I've passed it to a human advisor, who usually replies within two " \
           "working days [ADV-2.1]."
