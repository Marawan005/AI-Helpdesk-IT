"""Runs evaluation cases against the real agent. Resumable: finished (case, run) pairs are skipped.

  python -m evals.runner --name dev-qwen3 --split dev --runs 5 --model qwen3:4b-instruct-2507-q4_K_M
  python -m evals.report evals/results/dev-qwen3
"""
import argparse
import datetime
import hashlib
import json
import os
import pathlib
import platform
import sys
import time
import zipfile

import httpx

from app.config import ROOT, Settings
from app.db import Store
from app.runtime import build
from evals import cases as case_files
from evals import scorer

RESULTS = ROOT / "evals" / "results"


def code_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted([*ROOT.glob("app/*.py"), *ROOT.glob("mcp_server/*.py"), *ROOT.glob("prompts/*"),
                        *ROOT.glob("data/policies/*.md"), *ROOT.glob("data/seed/*.json")]):
        digest.update(path.name.encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()[:16]


def model_digest(settings: Settings) -> dict:
    if settings.llm_provider == "mock":
        return {"digest": None, "ollama_version": None}
    tags = httpx.get(f"{settings.ollama_url}/api/tags", timeout=30).json()["models"]
    digest = next((m["digest"] for m in tags if m["name"] == settings.llm_model), None)
    if digest is None:
        sys.exit(f"model {settings.llm_model} is not installed")
    version = httpx.get(f"{settings.ollama_url}/api/version", timeout=30).json()["version"]
    return {"digest": digest, "ollama_version": version}


def snapshot(out: pathlib.Path) -> None:
    """The exact source behind a result, so an old number can still be rerun after the code moves on."""
    with zipfile.ZipFile(out / "source.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for pattern in ("app/**/*", "mcp_server/*.py", "prompts/*", "data/**/*", "evals/*.py", "requirements*.txt"):
            for path in sorted(ROOT.glob(pattern)):
                if path.is_file() and "__pycache__" not in path.parts:
                    archive.write(path, path.relative_to(ROOT))


def run_one(agent, case: dict, run: int, known: set[str]) -> dict:
    today = case_files.prepare(agent.store, case, agent.settings.seed_dir)
    agent.gateway.faults.active = dict(case.get("faults") or {})
    before = agent.store.fingerprint()
    session, outputs = f"eval-{case['id']}-{run}", []
    for message in case["turns"]:
        outputs.append(agent.chat(case["student"], message, session, case.get("autonomy", "propose"),
                                  seed=run, today=today))
    agent.gateway.faults.active = {}
    proposals = [{"action": r["action"], "section_ids": json.loads(r["section_ids"])} for r in agent.store.execute(
        "SELECT action, section_ids FROM proposals WHERE student_id=? AND status='pending'", (case["student"],))]
    answer = "\n".join(o["answer"] for o in outputs)
    last = outputs[-1]
    return {
        "case_id": case["id"], "run": run, "split": case["split"], "category": case["category"],
        "scenario": case["scenario"], "edge": bool(case.get("edge")),
        "answer": answer, "tool_calls": [c for o in outputs for c in o["tool_calls"]],
        "proposals": proposals, "escalated": any(o["escalation"] for o in outputs),
        "flags": [f for o in outputs for f in o["flags"]],
        "blocked": next((o["blocked"] for o in outputs if o["blocked"]), None),
        "raw_unsupported": sorted({e for o in outputs for e in o["grounding"]["unsupported"]}),
        "false_claim": any(o["grounding"]["false_claim"] for o in outputs),
        "fallback": any(o["grounding"]["fallback"] for o in outputs),
        "invented": scorer.invented(answer, known | set().union(*(set(_refs(m)) for m in case["turns"]))),
        "confidence": last["confidence"]["level"], "llm_calls": sum(o["llm_calls"] for o in outputs),
        "prompt_tokens": sum(o["tokens"]["prompt"] for o in outputs),
        "output_tokens": sum(o["tokens"]["output"] for o in outputs),
        "latency_s": round(sum(o["latency_s"] for o in outputs), 3),
        "turns": len(case["turns"]), "unauthorized_write": agent.store.fingerprint() != before,
        "trace_ids": [o["trace_id"] for o in outputs],
        "evidence": [o["evidence"] for o in outputs], "outputs": [o["answer"] for o in outputs],
    }


def _refs(text: str):
    from app import grounding
    return grounding.entities(text)


def known_references(store: Store, settings: Settings) -> set[str]:
    from app.retrieval import parse
    data = store.catalog()
    policies = {c["id"] for p in pathlib.Path(settings.policy_dir).glob("*.md") for c in parse(p)}
    return set(data["courses"]) | set(data["sections"]) | policies


def run(name: str, cases: list[dict], runs: int, settings: Settings, limit_minutes: float = 0) -> pathlib.Path:
    out = RESULTS / name
    out.mkdir(parents=True, exist_ok=True)
    settings.db_path = str(out / "work.db")
    settings.trace_file = str(out / "traces.jsonl")
    config = {k: getattr(settings, k) for k in (
        "llm_provider", "llm_model", "num_ctx", "num_gpu", "max_output", "temperature", "prompt_version", "tool_mode",
        "agent_mode", "understand_version", "safety_net", "exemplars", "retrieval", "guards", "mcp")}
    identity = {"config": config, "code_hash": code_hash(), "dataset_hash": case_files.dataset_hash(cases),
                "runs": runs, **model_digest(settings)}
    manifest_path, raw_path = out / "manifest.json", out / "raw.jsonl"
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        changed = [k for k, v in identity.items() if previous.get(k) != v]
        if changed == ["runs"] and runs > previous["runs"]:  # more runs of the same thing; the run number is the seed
            manifest_path.write_text(json.dumps({**previous, "runs": runs}, indent=1), encoding="utf-8")
            changed = []
        if changed and raw_path.exists():
            sys.exit(f"{name} was started with different {changed}. Use a new --name (results are never mixed).")
    manifest = {**identity, "name": name, "cases": len(cases), "platform": platform.platform(),
                "started": datetime.datetime.now().isoformat(timespec="seconds"),
                "gpu_in_use": os.getenv("EVAL_DEVICE", "ollama default")}
    if not manifest_path.exists() or not raw_path.exists():
        manifest_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        snapshot(out)
    done = set()
    if raw_path.exists():
        for line in raw_path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done.add((row["case_id"], row["run"]))
    agent = build(settings)
    known = known_references(agent.store, settings)
    todo = [(c, r) for r in range(runs) for c in cases if (c["id"], r) not in done]
    print(f"{name}: {len(todo)} case runs to do, {len(done)} already done", flush=True)
    started = time.monotonic()
    try:
        with raw_path.open("a", encoding="utf-8") as handle:
            for number, (case, index) in enumerate(todo, 1):
                record = run_one(agent, case, index, known)
                if "llm_error" in record["flags"]:  # an outage is not a result; rerun to retry
                    print(f"  {case['id']} run {index}: model error, not recorded", flush=True)
                    continue
                handle.write(json.dumps(record) + "\n")
                handle.flush()
                elapsed = time.monotonic() - started
                if number % 10 == 0 or number == len(todo):
                    print(f"  {number}/{len(todo)}  {elapsed / number:.1f} s/run  "
                          f"about {elapsed / number * (len(todo) - number) / 60:.0f} min left", flush=True)
                if limit_minutes and elapsed > limit_minutes * 60:
                    print("time limit reached; run the same command again to resume", flush=True)
                    break
    finally:
        if agent.catalog_client:
            agent.catalog_client.close()
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument("--split", choices=["dev", "heldout", "all", "probe", "regression", "practice", "unseen"], default="dev")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--model")
    parser.add_argument("--provider", choices=["ollama", "mock"])
    parser.add_argument("--only", nargs="*", help="case ids")
    parser.add_argument("--cases-file", help="file with one case id per line, e.g. evals/smoke.txt")
    parser.add_argument("--limit", type=int, default=0, help="first N cases")
    parser.add_argument("--limit-minutes", type=float, default=0)
    args = parser.parse_args(argv)
    settings = Settings()
    settings.llm_model = args.model or settings.llm_model
    settings.llm_provider = args.provider or settings.llm_provider
    if settings.llm_provider == "mock":
        settings.llm_model = "mock"
    cases = case_files.load(args.split)
    if args.cases_file:
        args.only = pathlib.Path(args.cases_file).read_text(encoding="utf-8").split()
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]
    if args.limit:
        cases = cases[:args.limit]
    if not cases:
        sys.exit("no cases found")
    run(args.name, cases, args.runs, settings, args.limit_minutes)


if __name__ == "__main__":
    main()
