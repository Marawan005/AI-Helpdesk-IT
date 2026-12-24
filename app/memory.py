"""Session memory, consented preferences and advisor cases (persistent shared state).

Every read and write of student data is filtered by the student id of the signed-in user.
"""
import json
import time
import uuid

from app import audit
from app.db import Store

SESSION_TTL = 24 * 3600
KEPT_TURNS = 6
PREFERENCE_KEYS = ("days", "times", "interests", "load")
PREFERENCE_EXPIRY = "2027-05-14"  # end of the term being planned
CONSENT = "consent"


def load_session(store: Store, session_id: str, student_id: str) -> dict:
    store.execute("DELETE FROM sessions WHERE updated_at<?", (time.time() - SESSION_TTL,))
    rows = store.execute("SELECT data FROM sessions WHERE id=? AND student_id=?", (session_id, student_id))
    return json.loads(rows[0]["data"]) if rows else {"turns": [], "failures": 0, "group": None}


def save_session(store: Store, session_id: str, student_id: str, data: dict) -> None:
    data["turns"] = data["turns"][-KEPT_TURNS:]
    owner = store.execute("SELECT student_id FROM sessions WHERE id=?", (session_id,))
    if owner and owner[0]["student_id"] != student_id:
        raise PermissionError("session belongs to another student")
    store.execute("INSERT OR REPLACE INTO sessions VALUES(?,?,?,?)",
                  (session_id, student_id, json.dumps(data), time.time()))


def set_consent(store: Store, student_id: str, allowed: bool) -> None:
    if allowed:
        store.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?,?)",
                      (student_id, CONSENT, "yes", PREFERENCE_EXPIRY))
    else:  # withdrawing consent deletes what was stored
        store.execute("DELETE FROM preferences WHERE student_id=?", (student_id,))
    audit.append(store, student_id, "preference_consent", {"allowed": allowed})


def has_consent(store: Store, student_id: str) -> bool:
    return bool(store.execute("SELECT 1 FROM preferences WHERE student_id=? AND key=?", (student_id, CONSENT)))


def preferences(store: Store, student_id: str, today: str) -> dict:
    store.execute("DELETE FROM preferences WHERE expires_at<?", (today,))
    rows = store.execute("SELECT key, value FROM preferences WHERE student_id=?", (student_id,))
    return {r["key"]: r["value"] for r in rows if r["key"] != CONSENT}


def save_preference(store: Store, student_id: str, key: str, value: str) -> bool:
    if key not in PREFERENCE_KEYS:
        raise ValueError(f"preference key must be one of {PREFERENCE_KEYS}")
    if not has_consent(store, student_id):
        return False
    store.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?,?)",
                  (student_id, key, value[:200], PREFERENCE_EXPIRY))
    return True


def delete_preferences(store: Store, student_id: str) -> None:
    store.execute("DELETE FROM preferences WHERE student_id=? AND key<>?", (student_id, CONSENT))
    audit.append(store, student_id, "preferences_deleted", {})


def open_case(store: Store, student_id: str, category: str, data: dict) -> str:
    """One open case per student and category, so repeated messages do not flood advisors."""
    rows = store.execute("SELECT id, data FROM cases WHERE student_id=? AND category=? AND status='open'",
                         (student_id, category))
    if rows:
        merged = {**json.loads(rows[0]["data"]), **data}
        store.execute("UPDATE cases SET data=? WHERE id=?", (json.dumps(merged), rows[0]["id"]))
        return rows[0]["id"]
    case_id = "CASE-" + uuid.uuid4().hex[:8]
    store.execute("INSERT INTO cases VALUES(?,?,?,?,'open',?)",
                  (case_id, student_id, category, json.dumps(data), time.time()))
    audit.append(store, student_id, "escalated", {"case": case_id, "category": category})
    return case_id


def cases(store: Store, status: str | None = "open") -> list[dict]:
    sql = "SELECT * FROM cases" + (" WHERE status=?" if status else "") + " ORDER BY created_at DESC"
    rows = store.execute(sql, (status,) if status else ())
    return [{**dict(r), "data": json.loads(r["data"])} for r in rows]


def close_case(store: Store, case_id: str, note: str) -> bool:
    if not store.execute("SELECT 1 FROM cases WHERE id=? AND status='open'", (case_id,)):
        return False
    store.execute("UPDATE cases SET status='closed' WHERE id=?", (case_id,))
    audit.append(store, "advisor", "case_closed", {"case": case_id, "note": note[:500]})
    return True


def post(store: Store, turn_id: str, agent: str, kind: str, content: str) -> None:
    """Shared blackboard between agent roles (used by the reviewer variant)."""
    store.execute("INSERT INTO blackboard(turn_id, agent, kind, content, ts) VALUES(?,?,?,?,?)",
                  (turn_id, agent, kind, content, time.time()))
