"""Turns failing traces into candidate evaluation cases for a person to review.

Sources: students' "not helpful" feedback and Low-confidence turns in the trace file.
Text is already redacted by the telemetry layer. Nothing is added to the dataset automatically.

  python -m evals.export_failures var/traces.jsonl --out evals/candidates.yaml
"""
import argparse
import json
import pathlib

import yaml


def spans(path: pathlib.Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            yield json.loads(line)


def candidates(path: pathlib.Path) -> list[dict]:
    disliked, turns, tools = set(), {}, {}
    for span in spans(path):
        attributes = span.get("attributes") or {}
        trace = span.get("trace_id")
        if span.get("name") == "feedback" and attributes.get("helpful") is False:
            disliked.add(attributes.get("target_trace") or trace)
        elif span.get("name") == "turn":
            turns[trace] = attributes
        elif str(span.get("name", "")).startswith("tool."):
            tools.setdefault(trace, []).append({"name": attributes.get("tool"), "ok": attributes.get("ok"),
                                                "error": attributes.get("error")})
    out, seen = [], set()
    for trace, attributes in turns.items():
        reasons = []
        if trace in disliked:
            reasons.append("marked not helpful")
        if attributes.get("confidence") == "Low":
            reasons.append("low confidence")
        message = attributes.get("message")
        if not reasons or not message or message in seen:
            continue
        seen.add(message)
        out.append({"id": f"candidate-{len(out) + 1:03d}", "trace_id": trace, "why": reasons,
                    "turns": [message], "observed_intent": attributes.get("intent"),
                    "observed_tools": tools.get(trace, []), "observed_answer": attributes.get("answer"),
                    "expect": "TODO: a person writes the expected calls and outcome before this becomes a case"})
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("traces")
    parser.add_argument("--out", default="evals/candidates.yaml")
    parser.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()
    found = candidates(pathlib.Path(args.traces))[:args.limit]
    pathlib.Path(args.out).write_text(yaml.safe_dump(found, sort_keys=False, width=110), encoding="utf-8")
    print(f"{len(found)} candidate cases written to {args.out}")


if __name__ == "__main__":
    main()
