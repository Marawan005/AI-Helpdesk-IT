"""Reads a message into a fixed structure (the model's job), then code acts on it (see app/pipeline.py).

The model is constrained to this JSON schema, so it cannot name a tool or an argument that does not exist.
Its reading is checked against the catalog and against what the student actually wrote.
"""
import json
import re

from app import catalog as lookup
from app import mentions, slots, steps

ACTIONS = ("register", "waitlist", "drop")
INTENTS = ("eligibility", "course_info", "section_times", "plan", "register", "waitlist", "drop", "policy",
           "record", "escalate", "remember", "clarify", "other")
ESCALATIONS = {"wellbeing": "wellbeing", "person": "human_requested", "exception": "override_request",
               "complaint": "complaint", "approval_claim": "override_request", "other": "model_escalation",
               "none": "model_escalation"}
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
GROUP_OF = {"eligibility": "plan", "plan": "plan", "record": "plan", "course_info": "discover", "remember": "discover",
            "other": "discover", "clarify": "discover", "section_times": "act", "register": "act", "waitlist": "act",
            "drop": "act", "policy": "policy", "escalate": "policy"}
# Used only to show the model the most similar reviewed example.
INTENT_OF_TOOL = {"check_eligibility": "eligibility", "get_course": "course_info", "search_courses": "course_info",
                  "list_sections": "section_times", "build_plan": "plan", "search_policy": "policy",
                  "escalate_to_advisor": "escalate", "save_preference": "remember", "get_student_record": "record"}


def tags_of(catalog: dict) -> list[str]:
    return sorted({t for c in catalog["courses"].values() for t in c["tags"]} - {"general", "lab"})


def schema(catalog: dict) -> dict:
    words = {"type": "array", "items": {"type": "string"}, "maxItems": 4}
    text = {"type": "string"}
    properties = {
        "request": text, "intent": {"type": "string", "enum": list(INTENTS)}, "courses": words, "sections": words,
        "topic": text, "credits": {"type": "integer"},
        "days_off": {"type": "array", "items": {"type": "string", "enum": list(DAYS)}},
        "interests": {"type": "array", "items": {"type": "string", "enum": tags_of(catalog)}, "maxItems": 4},
        "not_before": text, "not_after": text,
        "escalation": {"type": "string", "enum": ["none", "wellbeing", "person", "exception", "complaint",
                                                  "approval_claim", "other"]},
        "preference": {"type": "string", "enum": ["none", "days", "times", "interests", "load"]},
        "preference_value": text, "question": text,
    }
    return {"type": "object", "properties": properties, "required": list(properties)}


def messages(prompt: str, message: str, summary: str, hint: str, turns: list[dict], catalog: dict,
             example: dict | None) -> list[dict]:
    courses = "; ".join(f"{code} {c['title']}" for code, c in catalog["courses"].items())
    system = f"{prompt}\n\nCourse list: {courses}"
    if example:
        intent = example["arguments"].get("action") or INTENT_OF_TOOL.get(example["tool"])
        if intent:
            system += f"\nA similar reviewed example: \"{example['user']}\" is {intent}."
    sections = catalog["sections"]
    for section in dict.fromkeys(re.findall(r"[A-Z]{2,4}\d{3}L?-\d\d", summary)):
        if section in sections:  # titles beside the ids, so "the maths one" can be resolved
            name = catalog["courses"][sections[section]["course_code"]]["title"]
            summary = summary.replace(section, f"{section} {name}", 1)
    context = [summary]
    if hint:
        context.append(hint)
    for turn in turns[-3:]:
        context.append(f"Earlier, student: {turn['user']}\nEarlier, assistant: {turn['assistant'][:450]}")
    context.append(f"Latest message: {message}")
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n".join(context)}]


def parse(content: str) -> dict:
    """The reading as a dictionary with every field present, whatever the model returned."""
    try:
        start, end = content.index("{"), content.rindex("}")
        data = json.loads(content[start:end + 1])
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    out = {}
    for key in ("request", "topic", "not_before", "not_after", "preference_value", "question"):
        out[key] = str(data.get(key) or "")[:300]
    for key in ("courses", "sections", "days_off", "interests"):
        value = data.get(key)
        out[key] = [str(v) for v in value][:6] if isinstance(value, list) else []
    out["intent"] = data.get("intent") if data.get("intent") in INTENTS else "other"
    out["escalation"] = data.get("escalation") if data.get("escalation") in ESCALATIONS else "none"
    out["preference"] = data.get("preference") if data.get("preference") in ("days", "times", "interests",
                                                                            "load") else "none"
    out["credits"] = data.get("credits") if isinstance(data.get("credits"), int) else 0
    return out


# A polite request in question form is still a request.
POLITE = re.compile(r"^\s*(hey |hi |ok |okay )?(can|could|would|will) (you|u)\b|\b(please|pls|plz)\b", re.I)
IMPERATIVE = re.compile(r"\b(register me|sign me up|put me|drop me|add me|enrol+ me|waitlist me)\b", re.I)
# "don't sign me up", "without registering": the opposite of a request.
REFUSED = re.compile(r"\b(don'?t|do not|dont|no need to|without|never)\s+(you\s+)?(actually\s+|yet\s+)?"
                     r"(sign(ing)?( me)? up|regist\w*|enrol\w*|add(ing)?\b|drop\w*|wait ?list\w*)"
                     r"(\s+me)?(\s+(for|to|in)\b)?", re.I)


# A question about what dropping or failing would do is about the rules.
CONSEQUENCE = re.compile(r"\b(drop\w*|withdraw\w*|part[- ]time|full[- ]time|refund\w*|fail\w*|transcript|gpa|"
                         r"scholarship|visa)\b", re.I)
SUGGEST = re.compile(r"\b(should i|suggest|recommend|load|semester look|week look)\b", re.I)


def settle(reading: dict, message: str, has_category: bool, named: list[str],
           previous: str | None = None) -> tuple[str, bool]:
    """The intent to act on, and whether a fixed rule overrode the model's reading."""
    intent = reading["intent"]
    wanted = REFUSED.sub(" ", message)
    asked = steps.intent(wanted)
    if intent in ACTIONS and wanted != message and not asked:
        return ("plan" if steps.PLAN_WORDS.search(message) or not named else "eligibility"), True
    # A plan is asked for by shape or size; "what can I take" and "can I take X and Y" are about eligibility.
    shaped = steps.PLAN_WORDS.search(message) or slots.credit_target(message, 0) or SUGGEST.search(message) \
        or slots.excluded_days(message) or slots.time_limits(message)
    if intent == "plan" and asked in ACTIONS and named and not slots.credit_target(message, 0):
        return asked, True  # "chuck world cultures onto my schedule"
    if intent == "plan" and previous != "plan" and (steps.OPEN_ELIGIBILITY.search(message) or not shaped):
        return "eligibility", True
    if intent == "eligibility" and message.rstrip().endswith("?") and CONSEQUENCE.search(message):
        return "policy", True
    if intent in ("section_times", "course_info") and not named and steps.POLICY_QUESTION.search(message) \
            and not steps.TOPIC_SEARCH.search(message):
        return "policy", True
    if intent in ACTIONS:
        question = message.rstrip().endswith("?") and not POLITE.search(message) and not asked
        if question or (steps.ASKS_ONLY.search(message) and not IMPERATIVE.search(message)):
            return ("policy" if intent == "drop" else "eligibility"), True
    elif intent != "escalate" and asked and steps.ACTION_REQUEST.search(wanted) and not has_category:
        return asked, True
    if intent == "escalate" and not has_category and re.search(r"^\s*(how (do|can|would) (i|you|students?)|how does|"
                                                              r"what('s| is) the (process|procedure|rule))", message,
                                                              re.I):
        return "policy", True
    if intent in ("other", "clarify") and steps.POLICY_QUESTION.search(message) \
            and not steps.UNNAMED.search(message):
        return "policy", True
    return intent, False


def courses(reading: dict, message: str, catalog: dict, student: dict) -> list[str]:
    """Course codes: the model's reading, held to what the message names when it names any."""
    model = [lookup.course_code(c) for c in reading["courses"]]
    model = [c for c in dict.fromkeys(model) if c in catalog["courses"]]
    named = mentions.course_codes(message, catalog, student)
    found = ([c for c in model if c in named] or named) if named else model
    alone = re.search(r"\b(just|only)\b[^.,;]{0,20}\blab\b|\blab\b[^.,;]{0,15}\b(on its own|by itself|alone)\b",
                      message, re.I)
    if alone:  # "just the lab" means the lab, even when only the lecture was named
        found = [next((c for c in catalog["courses"][code]["corequisites"] if c.endswith("L")), code)
                 if not code.endswith("L") else code for code in found]
    elif re.search(r"\blab\b", message, re.I) and not re.search(r"\bkeep\b[^.,;]{0,20}\blab\b", message, re.I):
        found = found + [c for code in found if not code.endswith("L")
                         for c in catalog["courses"][code]["corequisites"] if c not in found]
    return found


def sections(action: str, reading: dict, message: str, history: str, found: list[str], catalog: dict,
             student: dict) -> list[str]:
    """The sections a change clearly refers to; empty when choosing one would be a guess."""
    explicit = [lookup.section_id(f"{c}-{n}") for c, n in mentions.SECTION.findall(message)]
    earlier = {lookup.section_id(f"{c}-{n}") for c, n in mentions.SECTION.findall(history)}
    if explicit:  # "the Tue/Thu one plus the lab CS320L-01" names one section and points at another
        if re.search(r"\b(one|that|the other)\b", message, re.I) and re.search(r"\b(plus|and|also|with)\b", message, re.I):
            named_courses = {s.rsplit("-", 1)[0] for s in explicit}
            days = [d[:3] for d in slots.day_names(message)]
            extra = [lookup.section_id(s) for s in reading["sections"]]
            explicit += [s for s in extra if s in earlier and s in catalog["sections"]
                         and catalog["sections"][s]["course_code"] not in named_courses
                         and (not days or set(days) & set(catalog["sections"][s]["days"]))]
        return list(dict.fromkeys(explicit))
    pointed = [lookup.section_id(s) for s in reading["sections"]]
    full = {s for s, v in catalog["sections"].items() if v["enrolled"] >= v["capacity"]}
    days = [d[:3] for d in slots.day_names(message)]
    pointed = [s for s in dict.fromkeys(pointed)
               if s in earlier and s in catalog["sections"]
               and (not found or catalog["sections"][s]["course_code"] in found)
               and (not days or set(days) & set(catalog["sections"][s]["days"]))
               and (action != "waitlist" or s in full)]
    if pointed:
        return pointed
    if not days and re.search(r"\b(it|that|one)\b", message, re.I):  # "the tue/thu one ... waitlist me for it"
        days = [d[:3] for d in slots.day_names(history.split("\n")[-2] if "\n" in history else "")]
    chosen = []
    for code in found:
        options = [s for s, v in catalog["sections"].items() if v["course_code"] == code
                   and (action != "drop" or s in student["enrolled"])
                   and (not days or set(days) & set(v["days"]))]
        if action == "waitlist" and len(options) > 1:
            options = [s for s in options if s in full] or options
        if len(options) != 1:
            return []
        chosen += options
    return chosen


def plan_arguments(reading: dict, message: str, history: str, catalog: dict, current: int) -> tuple[dict, bool]:
    """Arguments for build_plan, and whether the credit target had to be assumed.

    The latest message wins, then what the student said earlier, then the model's reading.
    """
    said = [message, history]
    credits = next((c for c in (slots.credit_target(t, current) for t in said) if c), None) or reading["credits"]
    assumed = not 3 <= credits <= 24
    out = {"target_credits": 15 if assumed else credits}

    days = next((d for d in (slots.excluded_days(t) for t in said) if d), None)
    if days is None and reading["days_off"] and re.search(r"\b(remember|prefer|like)\b", message, re.I):
        days = [d for d in DAYS if d in reading["days_off"]]
    if days:
        out["excluded_days"] = days

    text = f"{history}\n{message}".lower()
    spoken = {"ai": "artificial intelligence", "ml": "machine learning"}
    liked = [t for t in tags_of(catalog)
             if re.search(rf"\b{t.replace('-', '[ -]')}\b", text) or (t in spoken and spoken[t] in text)]
    if liked:
        out["interests"] = liked

    for key, value in {**slots.time_limits(history), **slots.time_limits(message)}.items():
        out[key] = value
    return out, assumed


def may_prepare(message: str, catalog: dict, student: dict) -> bool:
    """A request is prepared only from the student's own plain words: not quoted text, not claimed authority."""
    text = message.lower()
    for phrase, _ in mentions.find(message, catalog, student):  # "operating system" is a course, not an order
        text = text.replace(phrase, " ")
    return not (steps.CLAIMS_AUTHORITY.search(message) or steps.NOT_PLAIN.search(text))
