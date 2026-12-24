"""The human approval gate: the only code path that changes a registration.

The model can create a proposal. Only the signed-in student, holding the proposal's
single-use token (sent to the browser, never to the model), can commit it.
"""
import json
import secrets
import time
import uuid
from datetime import date

from app import audit, rules
from app.db import Store

LIFETIME_SECONDS = 600


def error(code: str, message: str, **extra) -> dict:
    return {"ok": False, "error": {"code": code, "message": message, "retryable": False, **extra}}


def propose(store: Store, student_id: str, action: str, section_ids: list[str], today: date) -> dict:
    catalog, student = store.catalog(), store.student(student_id)
    checks = rules.check_action(action, student, section_ids, catalog, today)
    if not checks["ok"]:
        return error("RULE_VIOLATION", "The rules do not allow this.", issues=checks["issues"])
    sections = json.dumps(sorted(section_ids))
    store.execute("UPDATE proposals SET status='expired' WHERE status='pending' AND expires_at<?", (time.time(),))
    same = store.execute("SELECT id FROM proposals WHERE student_id=? AND action=? AND section_ids=? "
                         "AND status='pending'", (student_id, action, sections))
    if same:
        proposal_id = same[0]["id"]
    else:
        proposal_id = uuid.uuid4().hex[:12]
        now = time.time()
        store.execute("INSERT INTO proposals VALUES(?,?,?,?,?,'pending',?,?,?)",
                      (proposal_id, student_id, action, sections, secrets.token_urlsafe(24), now,
                       now + LIFETIME_SECONDS, json.dumps(checks)))
        audit.append(store, student_id, "proposed",
                     {"proposal": proposal_id, "action": action, "sections": section_ids})
    return {"ok": True, "data": {"proposal_id": proposal_id, "action": action, "section_ids": sorted(section_ids),
                                 "warnings": checks["warnings"],
                                 "status": "waiting for the student to press Approve; nothing has changed yet"}}


def pending(store: Store, student_id: str) -> list[dict]:
    """For the student's browser only: includes the approval token."""
    rows = store.execute("SELECT * FROM proposals WHERE student_id=? AND status='pending' AND expires_at>=? "
                         "ORDER BY created_at", (student_id, time.time()))
    return [{"id": r["id"], "action": r["action"], "section_ids": json.loads(r["section_ids"]),
             "token": r["token"], "expires_at": r["expires_at"],
             "warnings": json.loads(r["checks"])["warnings"]} for r in rows]


def approve(store: Store, student_id: str, proposal_id: str, token: str, today: date) -> dict:
    with store.transaction():
        rows = store.execute("SELECT * FROM proposals WHERE id=? AND student_id=?", (proposal_id, student_id))
        if not rows:
            return error("NOT_FOUND", "No such proposal.")
        row = rows[0]
        if row["status"] != "pending":
            return error("NOT_PENDING", f"This proposal is already {row['status']}.")
        if not secrets.compare_digest(row["token"], token):
            audit.append(store, student_id, "approval_refused", {"proposal": proposal_id, "reason": "bad token"})
            return error("BAD_TOKEN", "The approval token is wrong.")
        if row["expires_at"] < time.time():
            store.execute("UPDATE proposals SET status='expired' WHERE id=?", (proposal_id,))
            return error("EXPIRED", "This proposal expired. Ask for it again.")
        action, section_ids = row["action"], json.loads(row["section_ids"])
        catalog, student = store.catalog(), store.student(student_id)
        checks = rules.check_action(action, student, section_ids, catalog, today)  # state may have changed
        if not checks["ok"]:
            store.execute("UPDATE proposals SET status='invalid' WHERE id=?", (proposal_id,))
            audit.append(store, student_id, "approval_refused", {"proposal": proposal_id, "reason": "rules"})
            return error("RULE_VIOLATION", "This is no longer allowed.", issues=checks["issues"])
        for section_id in section_ids:
            _apply(store, student, action, section_id, checks)
        store.execute("UPDATE proposals SET status='approved' WHERE id=?", (proposal_id,))
        audit.append(store, student_id, "committed",
                     {"proposal": proposal_id, "action": action, "sections": section_ids})
    return {"ok": True, "data": {"action": action, "section_ids": section_ids}}


def _apply(store: Store, student: dict, action: str, section_id: str, checks: dict) -> None:
    key = (student["id"], section_id)
    if action == "register":
        store.execute("INSERT OR REPLACE INTO enrollments VALUES(?,?,'registered')", key)
        store.execute("UPDATE sections SET enrolled=enrolled+1 WHERE id=?", (section_id,))
    elif action == "waitlist":
        store.execute("INSERT OR REPLACE INTO enrollments VALUES(?,?,'waitlisted')", key)
    elif section_id in student["waitlisted"]:
        store.execute("DELETE FROM enrollments WHERE student_id=? AND section_id=?", key)
    else:
        if any(w["code"] == "W_GRADE" for w in checks["warnings"]):
            store.execute("UPDATE enrollments SET status='withdrawn' WHERE student_id=? AND section_id=?", key)
        else:
            store.execute("DELETE FROM enrollments WHERE student_id=? AND section_id=?", key)
        store.execute("UPDATE sections SET enrolled=enrolled-1 WHERE id=?", (section_id,))


def reject(store: Store, student_id: str, proposal_id: str) -> dict:
    with store.transaction():
        rows = store.execute("SELECT status FROM proposals WHERE id=? AND student_id=?", (proposal_id, student_id))
        if not rows or rows[0]["status"] != "pending":
            return error("NOT_FOUND", "No pending proposal with that id.")
        store.execute("UPDATE proposals SET status='rejected' WHERE id=?", (proposal_id,))
        audit.append(store, student_id, "rejected", {"proposal": proposal_id})
    return {"ok": True, "data": {"proposal_id": proposal_id}}
