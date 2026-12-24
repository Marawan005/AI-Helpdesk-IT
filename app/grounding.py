"""Checks that an answer only states what the tools returned."""
import re

ENTITY = re.compile(r"\b(?!REG-|CRD-|PRE-|SCH-|HLD-|CAP-|PRB-|GRD-|FEE-|AID-|ADV-|EXC-|TRN-|PRV-|INT-)"
                    r"([A-Z]{2,4})[ -]?(\d{3}L?)(?:-(\d{2}))?\b")
POLICY = re.compile(r"\b([A-Z]{3}-\d\.\d)\b")
NOT_A_PREFIX = {"CASE", "ROOM", "HTTP", "THE", "AND", "FOR", "ADD"}
# "Policy section 5.4.2" is not how this university numbers policies: such a reference is invented.
FAKE_SECTION = re.compile(r"\b(?:policy )?section \d+(?:\.\d+)+\b", re.I)
FALSE_CLAIM = re.compile(
    r"\b(i(?:'ve| have)?(?: now| already| successfully)? (registered|enrolled|dropped|added|removed|withdrawn|"
    r"waitlisted)|you(?:'re| are| have been)(?: now| successfully)? (registered|enrolled|dropped|added|removed|"
    r"withdrawn|waitlisted) (?:for|from|in|on)|(registration|drop) (was|is) (complete|successful|done))", re.I)


def entities(text: str) -> set[str]:
    """Course codes, section ids and policy ids mentioned in a text."""
    found = set()
    for prefix, number, section in ENTITY.findall(text):
        if prefix not in NOT_A_PREFIX:
            found.add(f"{prefix}{number}")
            if section:
                found.add(f"{prefix}{number}-{section}")
    return found | set(POLICY.findall(text))


def unsupported(answer: str, sources: str) -> list[str]:
    invented = {m for m in FAKE_SECTION.findall(answer) if m.lower() not in sources.lower()}
    return sorted((entities(answer) - entities(sources)) | invented)


def claims_action(answer: str, registered_sources: str = "") -> bool:
    """True if the answer says something was done. Only the approval button can do that."""
    match = FALSE_CLAIM.search(answer)
    if not match:
        return False
    # "You are registered for CS101" is a true statement about a current section.
    statement = match[0].lower()
    return not (statement.startswith("you") and re.search(r"(registered|enrolled) (for|in)", statement)
                and entities(answer) <= entities(registered_sources))
