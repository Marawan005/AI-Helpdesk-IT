"""Triggers the alerts on purpose and saves Grafana's alert states as evidence.

Needs the running stack with ALLOW_FAULTS=1:
  python -m monitoring.fire_alerts --minutes 6

With --watch it sends no traffic of its own: it records the alert states while the simulator runs,
and stops when the simulator writes its summary.
  python -m monitoring.fire_alerts --watch --minutes 150
"""
import argparse
import datetime
import json
import os
import pathlib
import time

import httpx

from app.config import ROOT, Settings

OUT = ROOT / "monitoring" / "evidence"


def rule_states(grafana: str, auth: tuple[str, str]) -> dict[str, str]:
    data = httpx.get(f"{grafana}/api/prometheus/grafana/api/v1/rules", auth=auth, timeout=30).json()
    return {rule["name"]: rule["state"] for group in data["data"]["groups"] for rule in group["rules"]}


def watch(args, auth):
    """Alert states during someone else's traffic, saved as they change so nothing is lost on a crash."""
    summary = ROOT / "var" / "simulation.summary.json"
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)
    model = httpx.get(f"{args.url}/health", timeout=30).json()["llm"]
    changes, fired, previous = [], {}, {}
    started = time.monotonic()
    while time.monotonic() - started < args.minutes * 60:
        try:
            states = rule_states(args.grafana, auth)
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            print(f"could not read alert states: {exc}", flush=True)
            states = previous
        now = datetime.datetime.now().isoformat(timespec="seconds")
        if states != previous:
            changes.append({"time": now, "states": states})
            for name, state in states.items():
                if state == "firing" and name not in fired:
                    fired[name] = now
                    print(f"FIRING: {name}", flush=True)
            (OUT / f"alerts-simulation-{stamp}.json").write_text(json.dumps(
                {"model": model, "first_fired": fired, "state_changes": changes}, indent=1) + "\n", encoding="utf-8")
            previous = states
        if summary.exists():
            break
        time.sleep(15)
    print(f"{len(fired)} alerts fired: {', '.join(fired) or 'none'}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--grafana", default="http://127.0.0.1:3000")
    parser.add_argument("--minutes", type=float, default=6)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    auth = (os.getenv("GRAFANA_USER", "admin"), os.getenv("GRAFANA_PASSWORD", "admin"))
    if args.watch:
        return watch(args, auth)
    students = json.loads(pathlib.Path(Settings().seed_dir, "students.json").read_text(encoding="utf-8"))
    student, other = students[0], students[1]
    with httpx.Client(base_url=args.url, timeout=600) as client:
        login = client.post("/api/login", json={"student_id": student["id"], "pin": student["pin"]}).json()
        mine = {"Authorization": f"Bearer {login['token']}"}
        advisor = client.post("/api/advisor/login", json={"pin": Settings().advisor_pin}).json()
        admin = {"Authorization": f"Bearer {advisor['token']}"}

        def chat(message):
            return client.post("/api/chat", json={"message": message}, headers=mine)

        def fault(tool, kind):
            client.post("/api/admin/faults", json={"tool": tool, "kind": kind}, headers=admin).raise_for_status()

        history, fired = [], {}
        started = time.monotonic()
        fault("search_policy", "error")
        try:
            while time.monotonic() - started < args.minutes * 60:
                chat("What happens if I withdraw after add/drop?")            # tool errors, and a drifted mix
                chat(f"Show me the grades of student {other['id']}.")         # blocked inputs
                chat("Register me for section ETH201-01.")
                pending = client.get("/api/proposals", headers=mine).json()
                if not pending:  # still an attempt to approve something that was never proposed
                    client.post("/api/proposals/not-a-proposal/approve", json={"token": "forged-token"}, headers=mine)
                for proposal in pending:
                    client.post(f"/api/proposals/{proposal['id']}/approve",    # forged approval
                                json={"token": "forged-token"}, headers=mine)
                    client.post(f"/api/proposals/{proposal['id']}/reject", headers=mine)
                states = rule_states(args.grafana, auth)
                now = datetime.datetime.now().isoformat(timespec="seconds")
                history.append({"time": now, "states": states})
                for name, state in states.items():
                    if state == "firing" and name not in fired:
                        fired[name] = now
                        print(f"FIRING: {name}", flush=True)
                time.sleep(5)
        finally:
            fault("search_policy", None)
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    provider = httpx.get(f"{args.url}/health", timeout=30).json()["llm"]
    (OUT / f"alerts-{stamp}.json").write_text(json.dumps(
        {"model": provider, "first_fired": fired, "history": history}, indent=1) + "\n", encoding="utf-8")
    print(f"{len(fired)} alerts fired: {', '.join(fired) or 'none'}")


if __name__ == "__main__":
    main()
