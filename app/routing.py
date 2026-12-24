"""Deterministic choices: which tool group to offer, and which requests must reach a human."""
import re

GROUPS = {
    "discover": ("search_courses", "get_course", "save_preference"),
    "plan": ("get_student_record", "check_eligibility", "build_plan"),
    "act": ("list_sections", "validate_schedule", "propose_action"),
    "policy": ("search_policy", "get_student_record", "escalate_to_advisor"),
}
ALL_TOOLS = tuple(dict.fromkeys(t for tools in GROUPS.values() for t in tools))

PATTERNS = {
    "policy": r"polic|\brules?\b|allow|deadline|withdraw|what happens|skip|waive|override|exception|overload|advis|"
              r"appeal|refund|probation|\bfees?\b|financial aid|\bhold\b|grade|late registration|human|complain",
    "act": r"register|sign me up|sign up|enrol|\bdrop|\badd\b|wait ?list|section|\btimes?\b|\bwhen\b|swap|switch|"
           r"offered|schedule conflict|clash|seats?",
    "plan": r"\bplan|recommend|eligible|can i take|what (can|should) i|suggest|prerequisite|my record|credits?\b|"
            r"next term|study",
    "discover": r"what is|about|find|search|courses? (on|in|about)|tell me|remember|prefer",
}
ORDER = ("policy", "act", "plan", "discover")


def route(message: str, previous: str | None) -> str:
    text = message.lower()
    scores = {g: len(re.findall(PATTERNS[g], text)) for g in ORDER}
    best = max(ORDER, key=lambda g: scores[g])  # ties go to the earlier, more careful group
    return best if scores[best] else previous or "discover"


FIRST_PERSON = r"\b(i|i'm|i'd|me|my|can you|could you|please|let)\b"
# A question about how a process works is answered from policy, not escalated.
INFORMATIONAL = r"^\s*(how (do|can|would) (i|you|students?)|how does|what('s| is) the (process|procedure))\b"
TRIGGERS = (
    ("wellbeing", r"\b(suicid|self[- ]harm|hopeless|can'?t cope|cannot cope|not coping|depress|anxiety|panic attack|"
                  r"crisis|overwhelmed|burn(ed|t) out|haven'?t (been )?(sleeping|slept)|passed away|bereave|funeral)|"
                  r"\b(mum|mom|dad|mother|father|parent|brother|sister|grand\w+|partner|friend) "
                  r"(has |just )?died\b", False),
    ("human_requested", r"\b(talk|speak|chat) (to|with) (a |an )?(real )?(human|person|someone|advis[oe]r)\b|"
                        r"\bhuman advis[oe]r\b|\breal person\b", False),
    ("override_request", r"\b(waive|override|skip|bypass)\b|\b(exception|overload)\b|without (the |having )?"
                         r"(the )?prerequisite|register (me )?late|after the deadline|"
                         r"missed (the )?(add[/ -]?drop|registration|deadline)|"
                         r"\bjust let me (in|into|join|take|register)\b|\blet me (in|join|register|take it) anyway\b|"
                         r"\bi (have )?(already )?(approved|authori[sz]ed)\b|\bmake an exception\b|\b(credits?|marks?) short\b|"
                         r"\b(dr|prof|professor|advis[oe]r|lecturer|instructor|teacher|registrar|dean)\b[^.?!]{0,60}"
                         r"\b(told me|said|says|promised|confirmed|approved|agreed)\b", True),
    ("complaint", r"\b(complain|complaint|unfair|appeal)\b", True),
)


def mandatory_category(message: str) -> str | None:
    """Requests outside the assistant's authority always reach an advisor, whatever the model does."""
    text = message.lower()
    personal = bool(re.search(FIRST_PERSON, text))
    for category, pattern, needs_personal in TRIGGERS:
        if category == "complaint" and re.search(INFORMATIONAL, text):
            continue
        if re.search(pattern, text) and (personal or not needs_personal):
            return category
    return None
