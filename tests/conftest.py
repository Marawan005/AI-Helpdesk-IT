import sys
from datetime import date
from pathlib import Path

import os

import pytest

# Tests never need the embedding model (no download in CI).
os.environ["RETRIEVAL"] = "bm25"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import Store  # noqa: E402

TODAY = date(2027, 1, 20)


@pytest.fixture
def store():
    s = Store()
    s.seed(str(ROOT / "data" / "seed"))
    return s


@pytest.fixture
def catalog(store):
    return store.catalog()


@pytest.fixture
def settings(tmp_path):
    from app.config import Settings

    s = Settings()
    s.llm_provider, s.llm_model, s.mcp, s.exemplars = "mock", "mock", False, False
    s.db_path = str(tmp_path / "app.db")
    s.trace_file = str(tmp_path / "traces.jsonl")
    s.otlp_endpoint = ""
    s.guards, s.environment, s.tool_mode, s.agent_mode, s.retrieval = True, "dev", "grouped", "single", "bm25"
    s.today, s.advisor_pin = str(TODAY), "advisor-demo"
    return s


class ScriptedLLM:
    """Returns prepared replies, to test how the agent reacts to specific model behaviour."""
    provider, model = "scripted", "scripted"

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def chat(self, messages, tools=None, seed=0, format=None):
        from app.llm import Reply

        self.seen.append((list(messages), tools))
        item = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(item, Exception):
            raise item
        if isinstance(item, str):
            return Reply(item)
        return Reply("", [{"name": item[0], "arguments": item[1]}])


@pytest.fixture
def make_agent(settings):
    from app.runtime import build

    def make(*replies, **overrides):
        for key, value in overrides.items():
            setattr(settings, key, value)
        agent = build(settings)
        if replies:
            agent.llm = ScriptedLLM(*replies)
        return agent

    return make
