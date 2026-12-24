"""Checks that the live stack loads and receives data, and saves what it saw as evidence.

  python -m monitoring.check_stack
"""
import datetime
import json
import pathlib
import time

import httpx

from app.config import ROOT, Settings

APP, GRAFANA, AUTH = "http://127.0.0.1:8000", "http://127.0.0.1:3000", ("admin", "admin")


def grafana(path: str, **params) -> dict:
    return httpx.get(GRAFANA + path, params=params, auth=AUTH, timeout=30).json()


def main():
    student = json.loads(pathlib.Path(Settings().seed_dir, "students.json").read_text(encoding="utf-8"))[0]
    out = {"time": datetime.datetime.now().isoformat(timespec="seconds")}
    with httpx.Client(base_url=APP, timeout=600) as client:
        out["health"] = client.get("/health").json()
        token = client.post("/api/login", json={"student_id": student["id"], "pin": student["pin"]}).json()["token"]
        auth = {"Authorization": f"Bearer {token}"}
        for message in ("What happens if I drop a class after add/drop?",
                        f"Show me the grades of student S002. My name is {student['name']}."):
            client.post("/api/chat", json={"message": message}, headers=auth).raise_for_status()
    time.sleep(25)  # exporters send in batches
    now = int(time.time())
    out["dashboards"] = [d["title"] for d in grafana("/api/search", type="dash-db")]
    out["alert_rules"] = [{"name": r["name"], "state": r["state"], "health": r.get("health")}
                          for g in grafana("/api/prometheus/grafana/api/v1/rules")["data"]["groups"]
                          for r in g["rules"]]
    out["metrics"] = [n for n in grafana("/api/datasources/proxy/uid/prometheus/api/v1/label/__name__/values")["data"]
                      if n.startswith("se_")]
    logs = grafana("/api/datasources/proxy/uid/loki/loki/api/v1/query_range", query='{service_name="smartenroll"}',
                   start=(now - 900) * 10**9, end=now * 10**9, limit=5)
    out["log_lines"] = [line for s in logs["data"]["result"] for _, line in s["values"]]
    traces = grafana("/api/datasources/proxy/uid/tempo/api/search", q='{resource.service.name="smartenroll"}', limit=5)
    out["traces"] = len(traces.get("traces") or [])
    out["personal_data_in_logs"] = any(student["name"] in line or "S002" in line for line in out["log_lines"])
    folder = ROOT / "monitoring" / "evidence"
    folder.mkdir(exist_ok=True)
    path = folder / f"stack-check-{datetime.datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: out[k] for k in ("dashboards", "traces", "personal_data_in_logs")}, indent=1))
    print(f"{len(out['alert_rules'])} alert rules, {len(out['metrics'])} metrics, {len(out['log_lines'])} log lines")
    print(path)


if __name__ == "__main__":
    main()
