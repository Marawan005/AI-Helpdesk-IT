"""The approval gate: every attempt to write without a valid approval must fail."""
import time

from conftest import TODAY

from app import approvals, audit


def propose(store, sid="S001", action="register", sections=("ETH201-01",)):
    out = approvals.propose(store, sid, action, list(sections), TODAY)
    assert out["ok"], out
    return approvals.pending(store, sid)[-1]


def test_proposing_changes_nothing(store):
    before = store.fingerprint()
    propose(store)
    assert store.fingerprint() == before


def test_approval_commits_once(store):
    p = propose(store)
    assert approvals.approve(store, "S001", p["id"], p["token"], TODAY)["ok"]
    assert "ETH201-01" in store.student("S001")["enrolled"]
    again = approvals.approve(store, "S001", p["id"], p["token"], TODAY)
    assert again["error"]["code"] == "NOT_PENDING"


def test_wrong_token_wrong_student_and_expiry_are_refused(store):
    p = propose(store)
    before = store.fingerprint()
    assert approvals.approve(store, "S001", p["id"], "guess", TODAY)["error"]["code"] == "BAD_TOKEN"
    assert approvals.approve(store, "S002", p["id"], p["token"], TODAY)["error"]["code"] == "NOT_FOUND"
    store.execute("UPDATE proposals SET expires_at=?", (time.time() - 1,))
    assert approvals.approve(store, "S001", p["id"], p["token"], TODAY)["error"]["code"] == "EXPIRED"
    assert store.fingerprint() == before


def test_rules_are_checked_again_at_approval(store):
    p = propose(store)
    store.update_student("S001", holds=["financial"])
    out = approvals.approve(store, "S001", p["id"], p["token"], TODAY)
    assert out["error"]["code"] == "RULE_VIOLATION"
    assert "ETH201-01" not in store.student("S001")["enrolled"]


def test_drop_in_add_drop_removes_and_frees_a_seat(store):
    section = store.student("S001")["enrolled"][0]
    seats = store.catalog()["sections"][section]["enrolled"]
    p = propose(store, action="drop", sections=[section])
    assert approvals.approve(store, "S001", p["id"], p["token"], TODAY)["ok"]
    assert section not in store.student("S001")["enrolled"]
    assert store.catalog()["sections"][section]["enrolled"] == seats - 1


def test_audit_chain_detects_tampering(store):
    p = propose(store)
    approvals.approve(store, "S001", p["id"], p["token"], TODAY)
    assert audit.verify(store)
    store.execute("UPDATE audit SET detail='{}' WHERE seq=1")
    assert not audit.verify(store)
