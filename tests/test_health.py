import httpx

from app import main


class FakeTags:
    def raise_for_status(self):
        pass

    def json(self):
        return {"models": [{"name": "m:1"}]}


def test_ok_when_model_present(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "m:1")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setattr(main.httpx, "get", lambda *a, **k: FakeTags())
    assert main.health()["status"] == "ok"


def test_degraded_when_ollama_down(monkeypatch):
    def refuse(*a, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setattr(main.httpx, "get", refuse)
    assert main.health()["status"] == "degraded"
