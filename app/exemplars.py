"""Dynamic exemplar selection: the most similar reviewed example is added to the prompt.

The bank is built from development data only; a test checks it against the held-out set.
"""
import json
import pathlib
import re

from app.config import ROOT

BANK = ROOT / "prompts" / "exemplars.jsonl"
MIN_SIMILARITY = 0.12
WORD = re.compile(r"[a-z]+")
STOP = {"the", "a", "i", "me", "my", "for", "to", "is", "of", "and", "can", "you", "what", "do", "in"}


def _words(text: str) -> set[str]:
    return set(WORD.findall(text.lower())) - STOP


def load(path: pathlib.Path = BANK) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def select(message: str, bank: list[dict], offered: set[str]) -> dict | None:
    """The closest exemplar (Jaccard similarity) whose tool is currently offered."""
    words, best, best_score = _words(message), None, MIN_SIMILARITY
    for item in bank:
        if item["tool"] not in offered:
            continue
        other = _words(item["user"])
        score = len(words & other) / max(len(words | other), 1)
        if score > best_score:
            best, best_score = item, score
    return best


def render(item: dict) -> str:
    return (f"Example. Student: \"{item['user']}\" You call {item['tool']} with "
            f"{json.dumps(item['arguments'])}. {item.get('note', '')}").strip()
