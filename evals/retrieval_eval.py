"""Compares BM25, embedding and hybrid retrieval on labelled policy queries.

Thresholds are chosen on the dev queries only and then measured unchanged on the held-out queries.

  python -m evals.retrieval_eval
"""
import json
import statistics
import time

import psutil

from app import retrieval
from app.config import ROOT, Settings

METHODS = ("bm25", "embed", "hybrid")
BM25_GRID = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0]
SIMILARITY_GRID = [0.45, 0.50, 0.55, 0.60, 0.62, 0.65, 0.68, 0.70]


def queries(split: str) -> list[dict]:
    path = ROOT / "evals" / "retrieval" / f"{split}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluate(index, method: str, items: list[dict]) -> dict:
    recall3, recall5, reciprocal, rejected, latencies = [], [], [], [], []
    for item in items:
        started = time.perf_counter()
        found = [h["id"] for h in index.search(item["query"], k=10, method=method)]
        latencies.append((time.perf_counter() - started) * 1000)
        relevant = set(item["relevant"])
        if not relevant:  # nothing in the policies answers this: the right result is nothing
            rejected.append(not found)
            continue
        recall3.append(len(relevant & set(found[:3])) / len(relevant))
        recall5.append(len(relevant & set(found[:5])) / len(relevant))
        reciprocal.append(next((1 / rank for rank, i in enumerate(found, 1) if i in relevant), 0.0))
    out = {"queries": len(items), "recall@3": round(statistics.fmean(recall3), 4),
           "recall@5": round(statistics.fmean(recall5), 4), "mrr": round(statistics.fmean(reciprocal), 4),
           "median_ms": round(statistics.median(latencies), 2)}
    if rejected:
        out["unanswerable_rejected"] = f"{sum(rejected)}/{len(rejected)}"
    return out


def score(result: dict) -> float:
    """Selection rule: recall@3 matters most, then rejecting unanswerable questions, then MRR."""
    done, total = map(int, result.get("unanswerable_rejected", "0/1").split("/"))
    return result["recall@3"] * 2 + done / total * 0.5 + result["mrr"]


def tune(index, items: list[dict]) -> dict:
    chosen = {}
    for name, method, grid in (("MIN_BM25", "bm25", BM25_GRID), ("MIN_SIMILARITY", "embed", SIMILARITY_GRID)):
        trials = []
        for value in grid:
            setattr(retrieval, name, value)
            trials.append((score(evaluate(index, method, items)), value))
        chosen[name] = max(trials)[1]  # ties prefer the stricter threshold
        setattr(retrieval, name, chosen[name])
    return chosen


def main():
    process = psutil.Process()
    index = retrieval.PolicyIndex(Settings().policy_dir)
    dev, held = queries("dev"), queries("heldout")
    before = process.memory_info().rss
    index.search("warm up", method="embed")  # loads the embedding model and embeds every section
    added_mb = round((process.memory_info().rss - before) / 2**20)
    thresholds = tune(index, dev)
    report = {"sections": len(index.chunks), "embedding_model": retrieval.EMBED_MODEL,
              "embedding_added_ram_mb": added_mb, "thresholds_chosen_on_dev": thresholds,
              "dev": {m: evaluate(index, m, dev) for m in METHODS},
              "heldout": {m: evaluate(index, m, held) for m in METHODS}}
    report["selected_on_dev"] = max(METHODS, key=lambda m: (score(report["dev"][m]), m == "bm25"))
    out = ROOT / "evals" / "results" / "retrieval.json"
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
