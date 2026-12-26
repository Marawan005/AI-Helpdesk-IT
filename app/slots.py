"""Reads days, times and credit totals from a student's words.

A small model often reverses these ("nothing before 10" becomes "finish by 10"), and they follow ordinary
English closely enough for code to read them. The model's value is used only where the words say nothing.
"""
import re

from app import rules

WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
DAY = re.compile(r"\b(mon|tue|tues|wed|weds|thu|thur|thurs|fri)(?:day|sday|nesday|rsday)?s?\b", re.I)
# Words that make the days in their clause the ones to keep free, or the only ones allowed.
BUSY = re.compile(r"\b(no|not|never|nothing|without|free|off|work|working|busy|can'?t|cannot|avoid|except|"
                  r"skip|hate|gone|out|taken|booked|unavailable|blocked)\b", re.I)
ONLY = re.compile(r"\b(only|just on|has to be|have to be|must be|needs? to be|can do|fit into)\b", re.I)

CLOCK = r"(\d{1,2})(?:[:.](\d\d))?\s*(am|pm)?(?!\s*(?:credits?|cr\b|hours?|courses?|classes|-))"
NOT = r"\b(?:no|not|nothing|never|dont|don'?t|avoid)\b[^.,;?!]{0,30}?"
EARLIEST = (rf"{NOT}\b(?:before|earlier than|until|till)\s+{CLOCK}",
            rf"\b(?:start(?:s|ing)?|begin(?:s|ning)?)\s+(?:at|from|after)\s+{CLOCK}",
            rf"\b(?:after|from)\s+{CLOCK}", rf"{CLOCK}\s*(?:or|and)\s+(?:later|after|onwards?)")
LATEST = (rf"{NOT}\b(?:after|later than|past)\s+{CLOCK}",
          rf"\b(?:finish(?:ed)?|done|end(?:s|ing)?|over|out|home|leave)\b[^.,;?!]{{0,15}}?\b(?:by|before|at)\s+{CLOCK}",
          rf"\bbefore\s+{CLOCK}", rf"\b(?:until|till|by)\s+{CLOCK}")


def day_names(text: str) -> list[str]:
    found = {d.group(1).lower()[:3] for d in DAY.finditer(text)}
    return [d for d in WEEK if d[:3].lower() in found]


def excluded_days(text: str) -> list[str] | None:
    """Days to keep free, or None when the words do not say."""
    busy, only = set(), set()
    for clause in re.split(r"[.;?!,]|\bso\b|\bbut\b", text):
        days = day_names(clause)
        if not days:
            continue
        if ONLY.search(clause):
            only |= set(days)
        elif BUSY.search(clause):
            busy |= set(days)
    if only:
        busy |= set(WEEK) - only
    return [d for d in WEEK if d in busy] or None


def _clock(match: re.Match) -> str | None:
    hour, minute, half = int(match[1]), match[2] or "00", (match[3] or "").lower()
    if half == "pm" and hour < 12 or not half and 1 <= hour <= 7:  # "done by 3" means the afternoon
        hour += 12
    return f"{hour:02d}:{minute}" if 7 <= hour <= 22 else None


def time_limits(text: str) -> dict:
    """earliest_start and latest_end as the words put them."""
    out, taken = {}, []
    text = re.sub(r"\bnoon\b|\bmidday\b|\blunch ?time\b", "12pm", text, flags=re.I)
    # "no classes after 5" must be read before the bare "after 5" inside it
    passes = (("earliest_start", EARLIEST[:1]), ("latest_end", LATEST[:1]),
              ("earliest_start", EARLIEST[1:]), ("latest_end", LATEST[1:]))
    for key, patterns in passes:
        for pattern in () if key in out else patterns:
            match = next((m for m in re.finditer(pattern, text, re.I)
                          if not any(m.start() < end and start < m.end() for start, end in taken)), None)
            value = match and _clock(match)
            if value:
                out[key] = value
                taken.append((match.start(), match.end()))
                break
    return out


def credit_target(text: str, current: int) -> int | None:
    """The total credits wanted, counting what the student already holds."""
    words = {"one": 1, "two": 2, "three": 3, "four": 4}
    count = r"(\d|one|two|three|four)"
    more = re.search(rf"\b{count}\s+(?:more|extra|additional)\b(?!\s*credits?\b)(?:\s+(\d)[\s-]*credit)?", text, re.I) \
        or re.search(rf"\b(?:add|plus|another)\s+{count}\b(?!\s*(?:-\s*)?credits?\b)(?:\s+(\d)[\s-]*credit)?", text,
                     re.I)
    if more:  # "2 more 3-credit ones" adds to what is already there
        number = words.get(more[1].lower()) or int(more[1])
        return current + number * int(more[2] or 3)
    total = re.search(r"\b(\d{1,2})[\s-]*(?:credits?|cr\b|hours?\b|credit hours?)(?!\s*(?:courses?|ones?|class))",
                      text, re.I) \
        or re.search(r"\b(?:up to|be on|get to|reach|hit|total of|make it|change (?:it )?to|bump it to)\s+(\d{1,2})\b"
                     r"(?!\s*(?:am|pm|:))", text, re.I)
    extra = re.search(r"\b(\d{1,2})\s*(?:more|extra|additional)\s+credits?\b", text, re.I)
    if extra:
        return current + int(extra[1])
    if total:
        return int(total[1])
    if re.search(r"\bfull[\s-]?time\b|\bminimum load\b|\blightest\b", text, re.I):
        return rules.FULL_TIME_CREDITS
    return None
