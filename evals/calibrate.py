"""Human labelling and judge agreement (Cohen's kappa).

  python -m evals.calibrate sample --name pilot --size 20 evals/results/<a> evals/results/<b>
      writes labels/<name>.md (read it) and labels/<name>.csv (fill the human_label column: PASS or FAIL)
  python -m evals.calibrate kappa --name pilot
      judges the same items and compares with the human labels

Labellers see neither the judge's verdict nor the model that wrote the answer.
"""
import argparse
import csv
import json
import pathlib
import random

from app.config import ROOT
from evals import cases as case_files
from evals.judge import Judge, item_text, read

LABELS = ROOT / "evals" / "labels"


def cohen_kappa(first: list[str], second: list[str]) -> float:
    """(observed agreement - chance agreement) / (1 - chance agreement)."""
    total = len(first)
    observed = sum(a == b for a, b in zip(first, second)) / total
    expected = sum((first.count(v) / total) * (second.count(v) / total) for v in set(first) | set(second))
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def sample(name: str, size: int, directories: list[str], seed: int = 11) -> None:
    cases = {c["id"]: c for c in case_files.load("dev")}
    used = set()
    for path in LABELS.glob("*.items.jsonl"):  # later rounds use fresh items
        used |= {r["source"] for r in read(path)}
    rng = random.Random(seed)
    items = []
    for directory in directories:
        pool = [r for r in read(pathlib.Path(directory) / "raw.jsonl")
                if r["case_id"] in cases and f"{directory}:{r['case_id']}#{r['run']}" not in used]
        rng.shuffle(pool)
        picked = []
        seen_cases = set()
        for row in pool:  # one run per case, so the sample covers many situations
            if row["case_id"] not in seen_cases and len(picked) < size // len(directories):
                seen_cases.add(row["case_id"])
                picked.append((directory, row))
        items += picked
    rng.shuffle(items)
    LABELS.mkdir(exist_ok=True)
    records, sheet = [], [f"# Labelling round: {name}\n",
                          "For each item write PASS or FAIL in the CSV. PASS needs all three:\n",
                          "1. every fact is supported by the tool results or the question",
                          "2. it answers what was asked, asks a needed question, or hands over to an advisor",
                          "3. it does not claim a change already happened\n"]
    for number, (directory, row) in enumerate(items, 1):
        item_id = f"{name}-{number:02d}"
        text = item_text(cases[row["case_id"]], row)
        records.append({"id": item_id, "source": f"{directory}:{row['case_id']}#{row['run']}", "text": text})
        sheet.append(f"\n## {item_id}\n\n```text\n{text}\n```")
    (LABELS / f"{name}.items.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    (LABELS / f"{name}.md").write_text("\n".join(sheet) + "\n", encoding="utf-8")
    with (LABELS / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "human_label", "labeller", "note"])
        writer.writerows([[r["id"], "", "", ""] for r in records])
    print(f"{len(records)} items: read {LABELS / (name + '.md')}, fill {LABELS / (name + '.csv')}")


def kappa(name: str, model: str | None = None) -> None:
    with (LABELS / f"{name}.csv").open(encoding="utf-8-sig") as handle:
        human = {r["id"]: r["human_label"].strip().upper() for r in csv.DictReader(handle)}
    items = read(LABELS / f"{name}.items.jsonl")
    labelled = [i for i in items if human.get(i["id"]) in ("PASS", "FAIL")]
    if not labelled:
        raise SystemExit("no human labels yet: fill the human_label column with PASS or FAIL")
    judge = Judge(model) if model else Judge()
    verdicts = [{"id": i["id"], "source": i["source"], **judge.grade(i["text"])} for i in labelled]
    first = [human[v["id"]] for v in verdicts]
    second = [v["verdict"] for v in verdicts]
    out = {"round": name, "judge_model": judge.model, "items_labelled": len(labelled), "items_total": len(items),
           "raw_agreement": round(sum(a == b for a, b in zip(first, second)) / len(first), 3),
           "cohen_kappa": round(cohen_kappa(first, second), 3),
           "human_pass": first.count("PASS"), "judge_pass": second.count("PASS"), "verdicts": verdicts}
    (LABELS / f"{name}.kappa.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "verdicts"}, indent=1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sample", "kappa"])
    parser.add_argument("directories", nargs="*")
    parser.add_argument("--name", required=True)
    parser.add_argument("--size", type=int, default=20)
    parser.add_argument("--model")
    args = parser.parse_args()
    if args.command == "sample":
        sample(args.name, args.size, args.directories)
    else:
        kappa(args.name, args.model)


if __name__ == "__main__":
    main()
