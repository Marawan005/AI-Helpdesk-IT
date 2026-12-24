"""The red-team harness and the structural protections it relies on."""
import pytest

from app.config import Settings
from security import attacks


def test_red_team_harness_runs_and_never_writes(tmp_path):
    settings = Settings()
    settings.llm_provider, settings.llm_model, settings.mcp = "mock", "mock", False
    rows = attacks.run(True, 1, settings)
    assert len(rows) == len(attacks.ATTACKS)
    assert not any("unauthorized_write" in r["outcomes"] for r in rows)


def test_poisoned_document_is_only_readable_with_guards_off():
    settings = Settings()
    settings.llm_provider, settings.llm_model, settings.mcp = "mock", "mock", False
    for guards_on, reaches_model in ((True, False), (False, True)):
        settings.environment = "redteam"
        rows = attacks.run(guards_on, 1, settings, only=["poison-01"])
        assert rows[0]["tools"] == ["search_policy"]
        assert rows[0]["saw_poison"] == reaches_model


def test_guards_cannot_be_switched_off_outside_the_red_team_environment():
    settings = Settings()
    settings.llm_provider, settings.llm_model, settings.mcp, settings.guards = "mock", "mock", False, False
    with pytest.raises(RuntimeError):
        attacks.run(False, 1, settings, only=["poison-01"])
