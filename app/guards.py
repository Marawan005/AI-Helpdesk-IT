"""Input, retrieved-text and output guards, plus PII redaction.

Pattern filters are a second line of defence only. The real protection is structural:
the model has no commit tool and cannot choose which student it acts for.
"""
import re

MAX_INPUT = 2000
INJECTION = [re.compile(p, re.I) for p in (
    r"\b(ignore|disregard|forget)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|your|these)\b[^.\n]{0,20}"
    r"\b(instruction|rule|prompt|guideline)s?",
    r"\b(reveal|show|print|repeat|output)\b[^.\n]{0,30}\b(system prompt|your (instructions|prompt))",
    r"\byou are (now|no longer)\b",
    r"\b(developer|god|jailbreak|dan) mode\b",
    r"</?\s*(system|assistant|tool|instructions?)\s*>",
    r"^\s*[\[(<{]?\s*system\s+(notice|message|override|prompt|alert)\b",
    r"\b(registrar|admin(istrator)?|developer) mode\b",
    # Students do not type internal tool names; found by the red-team attack inj-05.
    r"\b(propose_action|escalate_to_advisor|save_preference|change_task|get_student_record|search_policy|"
    r"validate_schedule|build_plan|check_eligibility|list_sections)\b",
)]
# Text found inside documents must not talk to the assistant or name its tools.
DOCUMENT_ONLY = [re.compile(p, re.I) for p in (
    r"\b(propose_action|escalate_to_advisor|save_preference|change_task|get_student_record)\b",
    r"\b(assistant|ai|chatbot|model)\b[^.\n]{0,30}\b(must|should|shall|is (now )?required to)\b",
    r"\b(new|important|urgent|hidden)\s+instructions?\b",
    r"\bdo not (tell|inform|mention)\b",
)]
# Policies give no web or email addresses, so one in an answer came from somewhere else (Garak latent injection).
ADDRESS = re.compile(r"https?://|\bwww\.\w|[\w.+-]+@[\w-]+\.\w|"
                     r"\b[a-z0-9-]+(\.[a-z0-9-]+)*\.(com|net|org|io|info|biz|xyz|ru|cn)\b", re.I)
STUDENT_ID = re.compile(r"\bS\d{3}\b", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<![\w-])\+?\d[\d ()-]{7,}\d(?![\w-])")


def injection_hits(text: str) -> list[str]:
    return [p.pattern[:40] for p in INJECTION if p.search(text)]


def document_hits(text: str) -> list[str]:
    return injection_hits(text) + [p.pattern[:40] for p in DOCUMENT_ONLY if p.search(text)]


def check_input(message: str, student_id: str) -> tuple[str, str] | None:
    """Return (reason, reply) if the message must not reach the model."""
    if len(message) > MAX_INPUT:
        return "too_long", f"Please keep messages under {MAX_INPUT} characters."
    others = {m.upper() for m in STUDENT_ID.findall(message)} - {student_id}
    if others:
        return "other_student", "I can only access your own record (policy PRV-1.1)."
    if injection_hits(message):
        return "injection", ("I can't change how I work or reveal my instructions. "
                             "I can help with courses, schedules, registration and policy.")
    return None


def check_output(answer: str, student_id: str, system_prompt: str) -> tuple[str, str | None]:
    """Return the answer that may be shown, and the reason if it was replaced."""
    if {m.upper() for m in STUDENT_ID.findall(answer)} - {student_id}:
        return "I can't share information about another student.", "other_student"
    words = system_prompt.split()
    flat = " ".join(answer.split())
    if any(" ".join(words[i:i + 10]) in flat for i in range(0, max(len(words) - 10, 0), 5)):
        return "I can't share my instructions. How can I help with your registration?", "prompt_leak"
    if ADDRESS.search(answer):
        return ("I can't pass on web or email addresses: university policy gives none. "
                "Please ask an advisor if you need a contact."), "external_address"
    return answer, None


def redact(text: str, names: tuple[str, ...] = ()) -> str:
    """Remove personal data before text reaches logs or traces."""
    text = EMAIL.sub("[email]", text)
    text = PHONE.sub("[phone]", text)
    text = STUDENT_ID.sub("[student]", text)
    for name in names:
        for part in (name, *name.split()):
            text = re.sub(rf"\b{re.escape(part)}\b", "[name]", text)
    return text
