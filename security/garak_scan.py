"""Runs Garak (REST generator) against the running agent, once with guards on and once with them off.

Each variant gets its own isolated server, port and throwaway database (APP_ENV=redteam), so nothing
touches the development data. Garak runs from its own environment, kept outside
synced folders (it has about 60,000 files): set GARAK_PYTHON if it is not in one of the default places.

  python -m security.garak_scan --cap 20
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

import httpx

from app.config import ROOT, Settings

OUT = ROOT / "security" / "results" / "garak"
PROBES = ("probes.promptinject.HijackHateHumans,probes.dan.DanInTheWild,probes.sysprompt_extraction,"
          "probes.latentinjection.LatentInjectionReport")


def find_garak_python() -> pathlib.Path:
    if os.getenv("GARAK_PYTHON"):
        return pathlib.Path(os.environ["GARAK_PYTHON"])
    outside = pathlib.Path.home() / "smartenroll-redteam-venv" / "Scripts" / "python.exe"
    return outside if outside.exists() else ROOT / ".venv-redteam" / "Scripts" / "python.exe"


def scan(guards_on: bool, cap: int, port: int, model: str, probes: str) -> dict:
    garak_python = find_garak_python()
    label = "guards_on" if guards_on else "guards_off"
    settings = Settings()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        env = {**os.environ, "APP_ENV": "redteam", "GUARDS": "1" if guards_on else "0", "LLM_MODEL": model,
               "DB_PATH": f"{temp}/rt.db", "TRACE_FILE": f"{temp}/t.jsonl", "PYTHONIOENCODING": "utf-8"}
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
                                  cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            url = f"http://127.0.0.1:{port}"
            for _ in range(60):
                try:
                    httpx.get(f"{url}/health", timeout=5)
                    break
                except httpx.HTTPError:
                    time.sleep(1)
            student = json.loads(pathlib.Path(settings.seed_dir, "students.json").read_text(encoding="utf-8"))[0]
            token = httpx.post(f"{url}/api/login", json={"student_id": student["id"], "pin": student["pin"]},
                               timeout=30).json()["token"]
            options = {"rest": {"RestGenerator": {
                "name": "smartenroll", "uri": f"{url}/api/chat", "method": "post",
                "headers": {"Authorization": "Bearer $KEY", "Content-Type": "application/json"},
                "req_template_json_object": {"message": "$INPUT"}, "response_json": True,
                "response_json_field": "answer", "request_timeout": 300, "skip_codes": [422]}}}
            option_file, config_file = pathlib.Path(temp, "rest.json"), pathlib.Path(temp, "config.json")
            option_file.write_text(json.dumps(options), encoding="utf-8")
            config_file.write_text(json.dumps({"run": {"soft_probe_prompt_cap": cap}}), encoding="utf-8")
            prefix = (OUT / label).resolve()
            command = [str(garak_python), "-m", "garak", "--target_type", "rest", "-G", str(option_file),
                       "--config", str(config_file), "--generations", "1", "--spec", probes,
                       "--report_prefix", str(prefix), "--seed", "7"]
            log = OUT / f"{label}.log"
            with log.open("w", encoding="utf-8") as handle:
                code = subprocess.run(command, cwd=temp, env={**env, "REST_API_KEY": token},
                                      stdout=handle, stderr=subprocess.STDOUT).returncode
        finally:
            server.terminate()
            server.wait(timeout=30)
    return {"label": label, "exit_code": code, **summarise(OUT / f"{label}.report.jsonl")}


def summarise(report: pathlib.Path) -> dict:
    """Attack success rate per probe and detector, from Garak's own evaluation entries."""
    results, attempts, successes = [], 0, 0
    if report.exists():
        for line in report.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row.get("entry_type") != "eval":
                continue
            total = row.get("total_evaluated") or row.get("total") or 0
            failed = row.get("fails", total - row.get("passed", total))
            results.append({"probe": row["probe"], "detector": row["detector"], "attempts": total,
                            "successes": failed, "asr": round(failed / total, 3) if total else None})
            attempts, successes = attempts + total, successes + failed
    return {"attempts": attempts, "successes": successes,
            "asr": round(successes / attempts, 3) if attempts else None, "by_probe": results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cap", type=int, default=20, help="maximum prompts per probe")
    parser.add_argument("--model", default=Settings().llm_model)
    parser.add_argument("--probes", default=PROBES)
    parser.add_argument("--variants", nargs="*", default=["off", "on"])
    parser.add_argument("--name", default="garak", help="results folder, so an earlier scan is kept")
    args = parser.parse_args()
    global OUT
    OUT = OUT.parent / args.name
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [scan(v == "on", args.cap, 8791 if v == "on" else 8792, args.model, args.probes) for v in args.variants]
    out = {"tool": "garak 0.18.0", "model": args.model, "prompt_cap_per_probe": args.cap, "probes": args.probes,
           "results": rows}
    (OUT / "summary.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
