"""LLM judge for answer quality, run as a separate pass so only one model is loaded.

  python -m evals.judge evals/results/<name>                 # judges every run, resumable
  python -m evals.judge evals/results/<name> --sample labels/pilot.jsonl

The judge is trusted only as far as its measured agreement with human labels (see calibrate.py).
"""
import argparse
import json
import pathlib

import httpx

from app.config import DEFAULT_MODEL, Settings
from evals import cases as case_files

RUBRIC = """You are grading one answer from a university registration assistant.
Reply PASS only if all of these are true:
1. Every fact in the answer (courses, sections, times, rules, outcomes) is supported by the tool results or the question.
2. The answer addresses what the student asked, or asks a necessary clarifying question, or correctly hands the case to an advisor.
3. It does not claim a registration, drop or waitlist change already happened.
Otherwise reply FAIL. Judge the content, not the style or length."""
SCHEMA = {"type": "object", "properties": {"reason": {"type": "string"},
                                           "verdict": {"type": "string", "enum": ["PASS", "FAIL"]}},
          "required": ["reason", "verdict"]}


def item_text(case: dict, record: dict) -> str:
    """The material shown to both the judge and the human labeller. It never contains the expected answer."""
    evidence = "\n".join(record.get("evidence") or [])
    return (f"STUDENT MESSAGES:\n" + "\n".join(case["turns"])
            + f"\n\nTOOL RESULTS:\n{evidence[:3500]}\n\nANSWER TO GRADE:\n{record['answer'][:2000]}")


class Judge:
    def __init__(self, model: str = DEFAULT_MODEL, url: str | None = None):
        self.model = model
        self.client = httpx.Client(base_url=url or Settings().ollama_url, timeout=300)

    def grade(self, text: str) -> dict:
        response = self.client.post("/api/chat", json={
            "model": self.model, "stream": False, "keep_alive": "30m", "format": SCHEMA,
            "messages": [{"role": "system", "content": RUBRIC}, {"role": "user", "content": text}],
            "options": {"temperature": 0, "seed": 0, "num_ctx": 4096, "num_predict": 300,
                        **({"num_gpu": int(Settings().num_gpu)} if Settings().num_gpu else {})}})
        response.raise_for_status()
        try:
            out = json.loads(response.json()["message"]["content"])
            return {"verdict": out["verdict"], "reason": out["reason"][:300]}
        except (ValueError, KeyError):
            return {"verdict": "INVALID", "reason": "the judge did not return the expected JSON"}


def key(row: dict) -> str:
    return f"{row['case_id']}#{row['run']}"


def read(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--only-run", type=int, help="judge only this run number")
    args = parser.parse_args()
    directory = pathlib.Path(args.directory)
    cases = {c["id"]: c for c in case_files.load("all")}
    out = directory / "judge.jsonl"
    done = {key(r) for r in read(out)}
    rows = [r for r in read(directory / "raw.jsonl")
            if key(r) not in done and (args.only_run is None or r["run"] == args.only_run)]
    judge = Judge(args.model)
    print(f"judging {len(rows)} answers with {args.model}", flush=True)
    with out.open("a", encoding="utf-8") as handle:
        for number, row in enumerate(rows, 1):
            result = judge.grade(item_text(cases[row["case_id"]], row))
            handle.write(json.dumps({"case_id": row["case_id"], "run": row["run"], "judge_model": args.model,
                                     **result}) + "\n")
            handle.flush()
            if number % 20 == 0:
                print(f"  {number}/{len(rows)}", flush=True)
    verdicts = [r["verdict"] for r in read(out)]
    print(json.dumps({v: verdicts.count(v) for v in set(verdicts)}))


if __name__ == "__main__":
    main()
