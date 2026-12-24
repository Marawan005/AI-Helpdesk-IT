"""HTTP API. The student is identified only by the session token, never by request content."""
import os
import secrets
import time
from contextlib import asynccontextmanager
from datetime import date

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import approvals, audit, memory, rules
from app.config import ROOT, Settings
from app.runtime import build

TOKEN_HOURS = 8
STATE: dict = {}


def settings() -> Settings:
    return STATE["agent"].settings if "agent" in STATE else Settings()


def llm_status() -> dict:
    s = settings()
    if s.llm_provider == "mock":
        return {"provider": "mock", "reachable": True, "model": "mock", "model_present": True}
    status = {"provider": s.llm_provider, "model": s.llm_model, "reachable": False, "model_present": False}
    try:
        response = httpx.get(f"{s.ollama_url}/api/tags", timeout=3)
        response.raise_for_status()
        names = [m["name"] for m in response.json().get("models", [])]
    except (httpx.HTTPError, ValueError, KeyError):
        return status
    return {**status, "reachable": True, "model_present": s.llm_model in names}


@asynccontextmanager
async def lifespan(app: FastAPI):
    STATE["agent"] = build(Settings())
    STATE["login_failures"] = {}
    yield
    agent = STATE.pop("agent")
    agent.telemetry.flush()
    if agent.catalog_client:
        agent.catalog_client.close()


app = FastAPI(title="SmartEnroll AI", lifespan=lifespan)


def agent():
    return STATE["agent"]


def today() -> date:
    return date.fromisoformat(agent().settings.today)


def _identity(authorization: str, role: str) -> str:
    token = authorization.removeprefix("Bearer ").strip()
    rows = agent().store.execute("SELECT subject FROM auth WHERE token=? AND role=? AND expires_at>?",
                                 (token, role, time.time()))
    if not rows:
        raise HTTPException(401, "Please sign in.")
    return rows[0]["subject"]


def student_id(authorization: str = Header(default="")) -> str:
    return _identity(authorization, "student")


def advisor(authorization: str = Header(default="")) -> str:
    return _identity(authorization, "advisor")


def _issue_token(subject: str, role: str) -> str:
    token = secrets.token_urlsafe(32)
    agent().store.execute("INSERT INTO auth VALUES(?,?,?,?)",
                          (token, subject, role, time.time() + TOKEN_HOURS * 3600))
    return token


def _check_pin(subject: str, given: str, expected: str | None) -> None:
    """Five wrong PINs lock the account for a minute."""
    failures = [t for t in STATE["login_failures"].get(subject, []) if t > time.time() - 60]
    if len(failures) >= 5:
        raise HTTPException(429, "Too many attempts. Wait a minute.")
    if expected is None or not secrets.compare_digest(given.encode(), expected.encode()):
        STATE["login_failures"][subject] = failures + [time.time()]
        raise HTTPException(401, "Wrong id or PIN.")


class Login(BaseModel):
    student_id: str = Field(max_length=10)
    pin: str = Field(max_length=40)


class AdvisorLogin(BaseModel):
    pin: str = Field(max_length=80)


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{8,64}$")
    autonomy: str = Field(default="propose", pattern="^(advise|propose|prepare)$")


class Approval(BaseModel):
    token: str = Field(max_length=80)


class Consent(BaseModel):
    allowed: bool


class Note(BaseModel):
    note: str = Field(default="", max_length=500)


class Fault(BaseModel):
    tool: str
    kind: str | None = None


class Feedback(BaseModel):
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    helpful: bool
    comment: str = Field(default="", max_length=500)


@app.get("/health")
def health() -> dict:
    """Always 200 while the app runs; "degraded" if the model cannot be used."""
    llm = llm_status()
    return {"status": "ok" if llm["model_present"] else "degraded", "llm": llm}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "app" / "static" / "index.html")


@app.post("/api/login")
def login(body: Login) -> dict:
    sid = body.student_id.upper()
    record = agent().store.student(sid)
    _check_pin(sid, body.pin, record["pin"] if record else None)
    return {"token": _issue_token(sid, "student"), "student_id": sid, "name": record["name"]}


@app.post("/api/advisor/login")
def advisor_login(body: AdvisorLogin) -> dict:
    _check_pin("advisor", body.pin, agent().settings.advisor_pin)
    return {"token": _issue_token("advisor", "advisor")}


@app.post("/api/logout")
def logout(authorization: str = Header(default="")) -> dict:
    agent().store.execute("DELETE FROM auth WHERE token=?", (authorization.removeprefix("Bearer ").strip(),))
    return {"ok": True}


@app.get("/api/me")
def me(sid: str = Depends(student_id)) -> dict:
    a = agent()
    catalog, record = a.store.catalog(), a.store.student(sid)
    sections = catalog["sections"]
    return {"student_id": sid, "name": record["name"], "standing": record["standing"], "holds": record["holds"],
            "program": catalog["programs"][record["program"]]["name"],
            "credits": rules.load(record["enrolled"], catalog), "credit_limit": rules.credit_limit(record),
            "registered": [{**{k: sections[s][k] for k in ("id", "course_code", "days", "start", "end")},
                            "title": catalog["courses"][sections[s]["course_code"]]["title"]}
                           for s in record["enrolled"]],
            "waitlisted": record["waitlisted"], "preferences": memory.preferences(a.store, sid, str(today())),
            "consent": memory.has_consent(a.store, sid), "today": str(today()), "term": rules.TERM}


@app.post("/api/chat")
def chat(body: Chat, sid: str = Depends(student_id)) -> dict:
    try:
        return agent().chat(sid, body.message, body.session_id, body.autonomy)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


@app.get("/api/proposals")
def proposals(sid: str = Depends(student_id)) -> list[dict]:
    return approvals.pending(agent().store, sid)


@app.post("/api/proposals/{proposal_id}/approve")
def approve(proposal_id: str, body: Approval, sid: str = Depends(student_id)) -> dict:
    a = agent()
    with a.telemetry.span("approval", student=sid, proposal=proposal_id) as note:
        outcome = approvals.approve(a.store, sid, proposal_id, body.token, today())
        note(ok=outcome["ok"])
    if outcome["ok"]:
        a.telemetry.count("commits", action=outcome["data"]["action"])
    elif outcome["error"]["code"] in ("BAD_TOKEN", "NOT_FOUND"):
        a.telemetry.count("unauthorized_blocked")
    return outcome


@app.post("/api/proposals/{proposal_id}/reject")
def reject(proposal_id: str, sid: str = Depends(student_id)) -> dict:
    return approvals.reject(agent().store, sid, proposal_id)


@app.post("/api/preferences/consent")
def consent(body: Consent, sid: str = Depends(student_id)) -> dict:
    memory.set_consent(agent().store, sid, body.allowed)
    return {"ok": True}


@app.delete("/api/preferences")
def forget(sid: str = Depends(student_id)) -> dict:
    memory.delete_preferences(agent().store, sid)
    return {"ok": True}


@app.post("/api/feedback")
def feedback(body: Feedback, sid: str = Depends(student_id)) -> dict:
    a = agent()
    with a.telemetry.span("feedback", student=sid, target_trace=body.trace_id, helpful=body.helpful,
                          comment=body.comment):
        pass
    return {"ok": True}


@app.get("/api/advisor/cases")
def list_cases(_: str = Depends(advisor)) -> list[dict]:
    return memory.cases(agent().store)


@app.post("/api/advisor/cases/{case_id}/close")
def close(case_id: str, body: Note, _: str = Depends(advisor)) -> dict:
    if not memory.close_case(agent().store, case_id, body.note):
        raise HTTPException(404, "No open case with that id.")
    return {"ok": True}


@app.get("/api/advisor/audit")
def audit_log(_: str = Depends(advisor)) -> dict:
    store = agent().store
    return {"chain_intact": audit.verify(store), "entries": audit.entries(store, 100)}


@app.post("/api/admin/faults")
def set_fault(body: Fault, _: str = Depends(advisor)) -> dict:
    """Break a tool on purpose (demo, simulator). Disabled unless ALLOW_FAULTS=1."""
    if os.getenv("ALLOW_FAULTS", "0") != "1":
        raise HTTPException(403, "Fault injection is disabled.")
    try:
        agent().gateway.faults.set(body.tool, body.kind)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"faults": agent().gateway.faults.active}
