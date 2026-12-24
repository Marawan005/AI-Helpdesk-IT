"""Loading evaluation cases and preparing the starting state each one describes."""
import hashlib
import pathlib
from datetime import date

import yaml

from app import memory
from app.db import Store

ROOT = pathlib.Path(__file__).resolve().parent
SPLITS = ("dev", "heldout")


def load(split: str) -> list[dict]:
    """All cases of a split ("dev", "heldout" or "all")."""
    names = SPLITS if split == "all" else (split,)
    cases = []
    for name in names:
        for path in sorted((ROOT / name).glob("*.yaml")):
            for case in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
                cases.append({**case, "split": name, "file": path.name})
    return cases


def dataset_hash(cases: list[dict]) -> str:
    text = yaml.safe_dump(sorted(cases, key=lambda c: c["id"]), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def prepare(store: Store, case: dict, seed_dir: str) -> date:
    """Reset the database and apply the case's setup. Returns the simulated date."""
    store.reset(seed_dir)
    setup = case.get("setup") or {}
    student = store.student(case["student"])
    changes = {}
    completed = [c for c in student["completed"] if c["course"] not in setup.get("completed_remove", [])]
    added = setup.get("completed_add", [])
    completed = [c for c in completed if c["course"] not in {a["course"] for a in added}] + added
    if completed != student["completed"]:
        changes["completed"] = completed
    for key in ("standing", "holds", "enrolled"):
        if key in setup:
            changes[key] = setup[key]
    if changes:
        store.update_student(case["student"], **changes)
    if setup.get("consent"):
        memory.set_consent(store, case["student"], True)
    return date.fromisoformat(str(case.get("date", "2027-01-20")))
