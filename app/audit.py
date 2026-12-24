"""Append-only audit log. Each entry includes the previous entry's hash, so edits are detectable."""
import hashlib
import json
import time

from app.db import Store


def _digest(prev: str, ts: float, actor: str, action: str, detail: str) -> str:
    return hashlib.sha256(json.dumps([prev, ts, actor, action, detail]).encode()).hexdigest()


def append(store: Store, actor: str, action: str, detail: dict) -> None:
    with store.lock:
        last = store.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1")
        prev = last[0]["hash"] if last else ""
        ts, text = time.time(), json.dumps(detail, sort_keys=True)
        store.execute("INSERT INTO audit(ts, actor, action, detail, prev_hash, hash) VALUES(?,?,?,?,?,?)",
                      (ts, actor, action, text, prev, _digest(prev, ts, actor, action, text)))


def entries(store: Store, limit: int = 200) -> list[dict]:
    rows = store.execute("SELECT * FROM audit ORDER BY seq DESC LIMIT ?", (limit,))
    return [dict(r) for r in rows]


def verify(store: Store) -> bool:
    prev = ""
    for r in store.execute("SELECT * FROM audit ORDER BY seq"):
        if r["prev_hash"] != prev or r["hash"] != _digest(prev, r["ts"], r["actor"], r["action"], r["detail"]):
            return False
        prev = r["hash"]
    return True
