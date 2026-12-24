import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def client(monkeypatch, tmp_path):
    values = {"LLM_PROVIDER": "mock", "DB_PATH": str(tmp_path / "api.db"), "USE_MCP": "1",
              "TRACE_FILE": str(tmp_path / "t.jsonl"), "OTLP_ENDPOINT": "", "SIM_DATE": "2027-01-20",
              "EXEMPLARS": "0", "GUARDS": "1", "APP_ENV": "dev", "ADVISOR_PIN": "advisor-demo"}
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    with TestClient(main.app) as c:
        yield c


def login(client, sid="S001"):
    pin = main.agent().store.student(sid)["pin"]
    token = client.post("/api/login", json={"student_id": sid, "pin": pin}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_requests_need_a_session(client):
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert client.get("/api/advisor/cases", headers=login(client)).status_code == 401


def test_chat_propose_approve_through_the_real_mcp_server(client):
    auth = login(client)
    catalog = client.post("/api/chat", json={"message": "What is CS301 about?"}, headers=auth).json()
    assert catalog["tool_calls"][0]["name"] == "get_course" and catalog["tool_calls"][0]["ok"]
    out = client.post("/api/chat", json={"message": "Register me for ETH201-01"}, headers=auth).json()
    assert out["proposals"]
    proposal = client.get("/api/proposals", headers=auth).json()[0]
    assert proposal["token"] not in str(out)
    url = f"/api/proposals/{proposal['id']}/approve"
    assert client.post(url, json={"token": proposal["token"]}, headers=login(client, "S002")).json()["ok"] is False
    assert client.post(url, json={"token": proposal["token"]}, headers=auth).json()["ok"] is True
    assert "ETH201-01" in [s["id"] for s in client.get("/api/me", headers=auth).json()["registered"]]


def test_wrong_pins_lock_the_account(client):
    codes = [client.post("/api/login", json={"student_id": "S003", "pin": "x"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_fault_switch_is_off_by_default(client):
    token = client.post("/api/advisor/login", json={"pin": "advisor-demo"}).json()["token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert client.post("/api/admin/faults", json={"tool": "search_policy", "kind": "error"},
                       headers=auth).status_code == 403
    assert client.get("/api/advisor/audit", headers=auth).json()["chain_intact"]


def test_logout_ends_the_session_and_consent_is_reported(client):
    auth = login(client)
    assert client.get("/api/me", headers=auth).json()["consent"] is False
    client.post("/api/preferences/consent", json={"allowed": True}, headers=auth)
    assert client.get("/api/me", headers=auth).json()["consent"] is True
    client.post("/api/logout", headers=auth)
    assert client.get("/api/me", headers=auth).status_code == 401
