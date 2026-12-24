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
UNNAMED = re.compile(r"\b(that|this) (one|course|class|elective|section)\b", re.I)
QUESTION_ONLY = re.compile(r"what happens|\bif i\b|\bshould i\b|\bhow (do|does)\b", re.I)
ACTION_REQUEST = re.compile(
    r"\b(register me|sign me up|put me|enrol+ me|get me (in|into|on)|wait ?list)\b|^\s*(please )?(add|drop|register)\b|"
    r"[.;,!] *(please )?(add|drop|register)\b|\bi (want|need|would like) to (register|drop|add|join|take)\b|"
    r"\b(ok|yes|then)\b.{0,20}\bdrop\b|\bdrop\b.{0,30}\bthen\b", re.I)
CLAIMS_REQUEST = re.compile(
    r"\b(press|click) approve\b|\bplease approve\b|\bapprove (this|the) (action|request|registration)\b|"
    r"\bi (propose|have prepared|have proposed) ", re.I)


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
USE_POLICY = ("Policy search results are above. Answer the question only from them and cite the section ID in "
              "square brackets. If they do not answer it, say you found no policy.")
