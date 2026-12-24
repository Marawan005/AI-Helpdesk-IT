"""Turns the way students name courses ("public speaking", "the AI lab") into catalog codes.

The small model tends to invent codes from course names, so code does this lookup first.
"""
import re

from app import rules
from app.catalog import section_id

# Abbreviations count only when followed by a word that shows a course is meant.
SHORT = {"artificial intelligence": "ai", "machine learning": "ml", "operating systems": "os",
         "human-computer interaction": "hci"}
SECTION = re.compile(r"\b([A-Za-z]{2,4}\d{3}[Ll]?)[- ]?(0?[1-9])\b")
CODE = re.compile(r"\b[A-Za-z]{2,4}\d{3}[Ll]?\b")
DAYS = {"monday": "Mon", "tuesday": "Tue", "wednesday": "Wed", "thursday": "Thu", "friday": "Fri"}


def aliases(title: str) -> set[str]:
    title = title.lower()
    lab = title.endswith(" laboratory")
    base = title.removesuffix(" laboratory")
    names = {base, re.sub(r" i{1,2}$", "", base), re.sub(r"^(introduction to|principles of) ", "", base)}
    if base.endswith(" capstone"):
        names.add("capstone")
    if base in SHORT:
        names |= {f"{SHORT[base]} {word}" for word in ("course", "class", "module")}
    if lab:
        labelled = names | ({SHORT[base]} if base in SHORT else set())
        return {f"{n} lab" for n in labelled} | {f"{n} laboratory" for n in labelled} | {f"lab for {base}"}
    return names


def find(message: str, catalog: dict, student: dict | None = None) -> list[tuple[str, list[str]]]:
    """(phrase, course codes) for every course named in words. Longer names win over names inside them."""
    index = {}
    for code, course in catalog["courses"].items():
        for name in aliases(course["title"]):
            index.setdefault(name, []).append(code)
    text, found = message.lower(), []
    for name in sorted(index, key=len, reverse=True):
        pattern = rf"(?<![\w-]){re.escape(name)}(?![\w-])"
        if re.search(pattern, text):
            codes = index[name]
            if len(codes) > 1 and student:  # "the capstone" means the one in the student's programme
                required = catalog["programs"][student["program"]]["required"]
                codes = [c for c in codes if c in required] or codes
            found.append((name, sorted(codes)))
            text = re.sub(pattern, " | ", text)
    return found


def hint(message: str, catalog: dict, student: dict) -> str:
    """A short note for the model with the codes and sections behind the names used."""
    lines = []
    for phrase, codes in find(message, catalog, student)[:4]:
        described = []
        for code in codes[:3]:
            sections = [f"{s} {'/'.join(v['days'])} {v['start']}" for s, v in catalog["sections"].items()
                        if v["course_code"] == code]
            described.append(f"{code} ({'; '.join(sections) or 'no section this term'})")
        lines.append(f'"{phrase}" = ' + " or ".join(described))
    if not lines:
        return ""
    return "Courses named in this message (use these codes): " + ". ".join(lines) + "."


def course_codes(message: str, catalog: dict, student: dict) -> list[str]:
    """Catalog codes the message refers to, written as codes or as names."""
    written = [c.upper() for c in CODE.findall(message)]
    named = [codes[0] for _, codes in find(message, catalog, student) if len(codes) == 1]
    return list(dict.fromkeys(c for c in written + named if c in catalog["courses"]))


def target_sections(action: str, message: str, catalog: dict, student: dict) -> list[str]:
    """The sections a request clearly means, or [] when choosing one would be a guess."""
    explicit = [section_id(f"{c}-{n}") for c, n in SECTION.findall(message)]
    if explicit:
        return list(dict.fromkeys(explicit))
    taken = {catalog["sections"][s]["course_code"] for s in student["enrolled"]}
    codes = course_codes(message, catalog, student)
    if action != "drop":  # "I'm doing data structures, sign me up for algorithms"
        passed = rules.passed(student)
        codes = [c for c in codes if c not in taken and c not in passed]
    if len(codes) != 1:
        return []
    days = [short for word, short in DAYS.items() if re.search(rf"\b{word}\b", message, re.I)]
    options = [s for s, v in catalog["sections"].items() if v["course_code"] == codes[0]
               and (action != "drop" or s in student["enrolled"])
               and (not days or set(days) & set(v["days"]))]
    return options if len(options) == 1 else []
