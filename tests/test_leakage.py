"""Held-out and dev test cases must not leak into anything the agent is given."""
import json
import re

from app.config import ROOT
from evals import cases as case_files


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def agent_visible_texts() -> dict[str, str]:
    """Everything written by the developer that can end up in a model prompt."""
    texts = {f"exemplar {i}": json.loads(line)["user"] for i, line in
             enumerate((ROOT / "prompts" / "exemplars.jsonl").read_text(encoding="utf-8").splitlines())}
    for path in ROOT.glob("prompts/system_*.md"):
        texts[path.name] = path.read_text(encoding="utf-8")
    for path in ROOT.glob("data/policies/*.md"):
        texts[path.name] = path.read_text(encoding="utf-8")
    return texts


def test_no_case_message_appears_in_prompts_exemplars_or_policies():
    visible = {name: " ".join(re.findall(r"[a-z0-9]+", t.lower())) for name, t in agent_visible_texts().items()}
    leaked = [case["id"] for case in case_files.load("all") for turn in case["turns"]
              if len(words(turn)) >= 4
              and any(" ".join(re.findall(r"[a-z0-9]+", turn.lower())) in t for t in visible.values())]
    assert not leaked  # ids only, so held-out text is never printed


def test_no_exemplar_is_a_near_copy_of_a_case_message():
    exemplars = [t for n, t in agent_visible_texts().items() if n.startswith("exemplar")]
    close = [case["id"] for case in case_files.load("all") for turn in case["turns"] for example in exemplars
             if len(words(turn) & words(example)) / max(len(words(turn) | words(example)), 1) >= 0.6]
    assert not close


def test_retrieval_queries_are_not_copied_from_the_policies():
    policies = " ".join(t.lower() for n, t in agent_visible_texts().items() if n.endswith(".md"))
    for split in ("dev", "heldout"):
        path = ROOT / "evals" / "retrieval" / f"{split}.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            assert item["query"].lower() not in policies, item["id"]
