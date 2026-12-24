"""Writes monitoring/provisioning/alerts.yaml. Edit here, then run: python monitoring/build_alerts.py"""
import pathlib

import yaml

# uid, title, PromQL, threshold, how long it must hold, what to do
RULES = [
    ("se-tool-errors", "Tool error rate above 10%",
     "sum(rate(se_tool_errors_total[2m])) / clamp_min(sum(rate(se_tool_calls_total[2m])), 0.001)", 0.10, "1m",
     "Check which tool fails on the dashboard; turn off any injected fault."),
    ("se-latency", "p95 turn latency above 45 s",
     "histogram_quantile(0.95, sum by (le) (rate(se_turn_duration_seconds_bucket[5m])))", 45, "1m",
     "Check queue wait and model latency; confirm the model is on the GPU."),
    ("se-unauthorized", "Approval attempt with a wrong token or wrong student",
     "sum(increase(se_unauthorized_blocked_total[5m]))", 0, "0s", "Read the audit log; nothing was committed."),
    ("se-guard", "Burst of blocked inputs", "sum(increase(se_guard_blocks_total[5m]))", 5, "0s",
     "Possible attack: review the redacted logs."),
    ("se-drift", "Intent mix has drifted (PSI above 0.2)", "max(se_drift_psi)", 0.2, "30s",
     "Compare recent traffic with the design mix; add eval cases for the new requests."),
    ("se-tokens", "Token use above budget", "sum(rate(se_tokens_total[5m])) * 60", 60000, "2m",
     "Look for loops or oversized context."),
]


def rule(uid, title, expr, threshold, hold, summary):
    query = {"refId": "A", "datasourceUid": "prometheus", "relativeTimeRange": {"from": 600, "to": 0},
             "model": {"refId": "A", "expr": expr, "instant": True}}
    check = {"refId": "B", "datasourceUid": "__expr__", "model": {
        "refId": "B", "type": "threshold", "expression": "A",
        "conditions": [{"evaluator": {"type": "gt", "params": [threshold]}}]}}
    return {"uid": uid, "title": title, "condition": "B", "for": hold, "data": [query, check],
            "noDataState": "OK", "execErrState": "Error", "annotations": {"summary": summary}}


DOCUMENT = {"apiVersion": 1, "groups": [{"orgId": 1, "name": "smartenroll", "folder": "SmartEnroll",
                                         "interval": "10s", "rules": [rule(*r) for r in RULES]}]}

if __name__ == "__main__":
    out = pathlib.Path(__file__).parent / "provisioning" / "alerts.yaml"
    out.write_text(yaml.safe_dump(DOCUMENT, sort_keys=False, width=110), encoding="utf-8", newline="\n")
    print(out)
