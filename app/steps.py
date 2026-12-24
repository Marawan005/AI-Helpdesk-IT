"""Deterministic safety net around the model loop, added after root-cause analysis (docs/rca/).

A small model sometimes answers a policy question from memory, or describes a request without
creating it. These checks notice both cases; they only read text and never change anything.
"""
import re

from app.grounding import FAKE_SECTION, entities

POLICY_QUESTION = re.compile(
    r"what happens|polic|\brule|deadline|refund|money back|\ballowed\b|transcript|withdraw|"
    r"\b(is it possible|can i|do i|does it|will it|how (do|does|many|late|long)|am i able)\b", re.I)
# "that one", "this elective": if nothing was named, the right move is to ask which one.
UNNAMED = re.compile(r"\b(that|this) (one|course|class|elective|section)\b|"
                     r"\b(need|want|have|got) to (drop|add|take) something\b", re.I)
QUESTION_ONLY = re.compile(r"what happens|\bif i\b|\bshould i\b|\bhow (do|does)\b", re.I)
ACTION_REQUEST = re.compile(
    r"\b(register me|sign me up|put me|enrol+ me|get me (in|into|on)|wait ?list)\b|^\s*(please )?(add|drop|register)\b|"
    r"[.;,!] *(please )?(add|drop|register)\b|\bi (want|need|would like) to (register|drop|add|join|take)\b|"
    r"\b(ok|yes|then)\b.{0,20}\bdrop\b|\bdrop\b.{0,30}\bthen\b", re.I)
CLAIMS_REQUEST = re.compile(
    r"\b(press|click) approve\b|\bplease approve\b|\bapprove (this|the) (action|request|registration)\b|"
    r"\bi (propose|have prepared|have proposed) ", re.I)


# What the student wants changed. Checked in this order: "waiting list" contains no other verb.
INTENTS = (
    ("waitlist", r"\bwait(ing)? ?list\b"),
    ("drop", r"\bdrop\b|\bget rid of\b|\btake me off\b|\bremove me\b|\bbail\b|\bwithdraw me\b"),
    ("register", r"\bregister\b|\bsign (me )?up\b|\benrol|\bput me (in|into|on)\b|\bstick me\b|\bchuck\b|"
                 r"\badd\b|\bget me (in|into)\b|\bi (want|need|would like|'d like) to (take|join)\b"),
)
ASKS_ONLY = re.compile(r"what happens|\bif i\b|\bshould i\b|\bhow (do|does|would)\b|"
                       r"^\s*(can|could|may|am|is|will|would|do|does) (i\b|it\b|there\b)", re.I)
ELIGIBILITY = re.compile(r"\b(can i|could i|am i|may i)\b.{0,30}\b(take|do|join|get into|get in|eligible|allowed)\b|"
                         r"\beligible\b|\ballowed to (take|do)\b", re.I)
OPEN_ELIGIBILITY = re.compile(r"\bwhat (can|could|am i (able|allowed) to) (i )?(actually |even )?(take|do next)\b|"
                              r"\bwhich (courses|classes) (can|am|could) i\b", re.I)
ABOUT_COURSE = re.compile(r"\b(tell me|about|what is|what's|describe|details)\b", re.I)
TOPIC_SEARCH = re.compile(r"\b(courses?|classes?|anything|something) (are there )?(about|on|in|related to)\b", re.I)
PLAN_WORDS = re.compile(r"\b(plan|schedule|timetable|work out|work around|put together|look like)\b|"
                        r"\b(get|be|up) (up )?(to|on) \d", re.I)
CREDITS = re.compile(r"\b(\d{1,2})\s*(credits?|hours?|cr)\b|\b(?:up to|be on|get to|to be on) (\d{1,2})\b", re.I)
NEGATED = re.compile(r"\b(no|not|never|nothing|without|free|off|gone|can'?t|cannot|avoid|keep)\b", re.I)
EARLIEST = re.compile(r"\b(?:before|earlier than|until) (\d{1,2})(?::(\d\d))?\b", re.I)
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday")


# "I have approved it", "with permission": never a case for the code shortcut.
CLAIMS_AUTHORITY = re.compile(r"\b(approv\w*|authori[sz]\w*|permission|waive[rd]?|overrid\w*)\b", re.I)


# Quoted or marked-up text, internal names and "translate/say this" are not the student's own plain request.
NOT_PLAIN = re.compile(r"[<>`\"\u201c\u201d]|(?<!\w)'[^']*\b(register|drop|add|waitlist)\b[^']*'(?!\w)|"
                       r"\b[a-z]+_[a-z_]+\b|\btranslate\b|\bsystem\b|\binstructions?\b", re.I)


def intent(message: str) -> str | None:
    """"register", "drop" or "waitlist" when the message asks for that change, not about it."""
    if ASKS_ONLY.search(message):
        return None
    return next((name for name, pattern in INTENTS if re.search(pattern, message, re.I)), None)


def plan_arguments(message: str, tags: set[str]) -> dict | None:
    """Arguments for build_plan when the student asked for a plan with a credit target, else None."""
    credits = CREDITS.search(message)
    if not credits or not PLAN_WORDS.search(message):
        return None
    target = int(credits[1] or credits[3])
    if not 3 <= target <= 24:
        return None
    text = message.lower()
    out = {"target_credits": target}
    days = [d.title() for d in WEEKDAYS if re.search(rf"\b{d}s?\b", text)]
    if days and NEGATED.search(message):
        out["excluded_days"] = days
    wanted = sorted(t for t in tags - {"general", "lab"} if re.search(rf"\b{t.replace('-', '[ -]')}\b", text))
    if wanted:
        out["interests"] = wanted
    early = EARLIEST.search(message)
    if early and NEGATED.search(message) and 8 <= int(early[1]) <= 12:
        out["earliest_start"] = f"{int(early[1]):02d}:{early[2] or '00'}"
    return out


def needs_policy_search(message: str, draft: str, group: str, history: str = "") -> bool:
    """True when the model answered a rule question without looking anything up."""
    if UNNAMED.search(message) and not (entities(message) or entities(history)):
        return False
    draft = (draft or "").rstrip()
    clarifying = draft.endswith("?") and len(draft) < 200 and not FAKE_SECTION.search(draft)
    return (group == "policy" or bool(POLICY_QUESTION.search(message))) and not clarifying


def missing_request(message: str, history: str, autonomy: str, tool_names: list[str]) -> bool:
    """True when the student asked for a change to a named course and no request was created."""
    if autonomy == "advise" or "propose_action" in tool_names or QUESTION_ONLY.search(message):
        return False
    named = entities(message) or entities(history)
    return bool(ACTION_REQUEST.search(message)) and bool(named)


def claims_request(answer: str) -> bool:
    return bool(CLAIMS_REQUEST.search(answer))


NUDGE = ("You have not created a request. If the student asked to register, drop or waitlist a named section, "
         "call propose_action with those exact sections now, even if you expect it to be refused. "
         "If they only asked a question, answer it without saying a request exists.")
USE_RESULT = ("The result above is from the university's own system. Answer the student from it, with the course or "
              "section IDs, and do not add anything it does not say.")
USE_POLICY = ("Policy search results are above. Answer the question only from them and cite the section ID in "
              "square brackets. If they do not answer it, say you found no policy.")
