"""Writes monitoring/dashboards/smartenroll.json. Edit here, then run: python monitoring/build_dashboard.py"""
import json
import pathlib

PROM = {"type": "prometheus", "uid": "prometheus"}


def panel(number, title, queries, kind="timeseries", unit="short", x=0, y=0, w=12):
    return {"id": number, "title": title, "type": kind, "datasource": PROM,
            "gridPos": {"x": x, "y": y, "w": w, "h": 8},
            "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
            "targets": [{"refId": chr(65 + i), "expr": expr, "legendFormat": legend, "datasource": PROM}
                        for i, (expr, legend) in enumerate(queries)]}


def quantile(metric, q, by=""):
    group = f"le, {by}" if by else "le"
    return f"histogram_quantile({q}, sum by ({group}) (rate({metric}_bucket[5m])))"


PANELS = [
    panel(1, "Requests per minute", [("sum(rate(se_requests_total[5m])) * 60", "requests")]),
    panel(2, "Turn latency (p50, p95)", [(quantile("se_turn_duration_seconds", 0.5), "p50"),
                                         (quantile("se_turn_duration_seconds", 0.95), "p95")], unit="s", x=12),
    panel(3, "Model call latency and queue wait (p95)",
          [(quantile("se_llm_duration_seconds", 0.95), "model"),
           (quantile("se_queue_wait_seconds", 0.95), "queue")], unit="s", y=8),
    panel(4, "Tokens per minute", [("sum by (model) (rate(se_tokens_total[5m])) * 60", "{{model}}")], x=12, y=8),
    panel(5, "Tool calls by tool", [("sum by (tool) (rate(se_tool_calls_total[5m])) * 60", "{{tool}}")], y=16),
    panel(6, "Tool errors by code", [("sum by (tool, code) (rate(se_tool_errors_total[5m])) * 60",
                                      "{{tool}} {{code}}")], x=12, y=16),
    panel(7, "Guard blocks and refused approvals",
          [("sum by (reason) (increase(se_guard_blocks_total[5m]))", "{{reason}}"),
           ("sum(increase(se_unauthorized_blocked_total[5m]))", "bad approval")], y=24),
    panel(8, "Proposals, approvals and escalations",
          [("sum(increase(se_proposals_total[5m]))", "proposed"),
           ("sum(increase(se_commits_total[5m]))", "approved"),
           ("sum(increase(se_escalations_total[5m]))", "escalated")], x=12, y=24),
    panel(9, "Unverifiable model drafts", [("sum(increase(se_ungrounded_total[5m]))", "drafts rejected")], y=32),
    panel(10, "Intent drift (PSI)", [("max(se_drift_psi)", "PSI")], x=12, y=32),
    {"id": 11, "title": "Application logs (redacted)", "type": "logs",
     "datasource": {"type": "loki", "uid": "loki"}, "gridPos": {"x": 0, "y": 40, "w": 24, "h": 8},
     "targets": [{"refId": "A", "expr": '{service_name="smartenroll"}', "datasource": {"type": "loki", "uid": "loki"}}]},
    {"id": 12, "title": "Recent traces", "type": "table", "datasource": {"type": "tempo", "uid": "tempo"},
     "gridPos": {"x": 0, "y": 48, "w": 24, "h": 8},
     "targets": [{"refId": "A", "queryType": "traceql", "query": '{resource.service.name="smartenroll"}',
                  "limit": 20, "datasource": {"type": "tempo", "uid": "tempo"}}]},
]

DASHBOARD = {"uid": "smartenroll", "title": "SmartEnroll", "schemaVersion": 39, "refresh": "10s",
             "time": {"from": "now-30m", "to": "now"}, "panels": PANELS}

if __name__ == "__main__":
    out = pathlib.Path(__file__).parent / "dashboards" / "smartenroll.json"
    out.write_text(json.dumps(DASHBOARD, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(out)
