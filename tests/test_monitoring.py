"""Drift detection, traffic generation, trace export and the dashboard and alert files."""
import collections
import json

import yaml

from app import drift
from app.config import ROOT, Settings
from evals.export_failures import candidates
from simulator import simulate


def seed(name):
    return json.loads((ROOT / "data" / "seed" / name).read_text(encoding="utf-8"))


def test_psi_is_zero_for_the_same_mix_and_large_after_a_shift():
    assert drift.psi(drift.REFERENCE, drift.REFERENCE) < 1e-9
    assert drift.psi(drift.REFERENCE, simulate.DRIFTED) > drift.THRESHOLD


def test_monitor_waits_for_enough_data_then_reports_a_shift():
    monitor = drift.Monitor()
    values = [monitor.add("policy") for _ in range(drift.MINIMUM)]
    assert values[-2] is None and values[-1] > drift.THRESHOLD


def test_simulated_traffic_is_repeatable_has_faults_and_drifts():
    catalog, students = seed("catalog.json"), seed("students.json")
    plans = [simulate.plan_session(i, 320, 7, catalog, students) for i in range(320)]
    assert plans == [simulate.plan_session(i, 320, 7, catalog, students) for i in range(320)]
    assert 20 <= sum(bool(p["fault"]) for p in plans) <= 80
    early, late = (collections.Counter(t["intent"] for p in part for t in p["turns"])
                   for part in (plans[:256], plans[256:]))
    assert late["policy"] / sum(late.values()) > 2 * early["policy"] / sum(early.values())


def test_disliked_and_low_confidence_turns_become_candidates(tmp_path):
    spans = [{"name": "turn", "trace_id": "a", "attributes": {"message": "q1", "confidence": "Low"}},
             {"name": "turn", "trace_id": "b", "attributes": {"message": "q2", "confidence": "High"}},
             {"name": "turn", "trace_id": "c", "attributes": {"message": "q3", "confidence": "High"}},
             {"name": "feedback", "trace_id": "d", "attributes": {"helpful": False, "target_trace": "b"}}]
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(map(json.dumps, spans)), encoding="utf-8")
    assert [c["turns"] for c in candidates(path)] == [["q1"], ["q2"]]


def test_there_are_at_least_three_alerts_and_every_metric_they_use_exists():
    document = yaml.safe_load((ROOT / "monitoring" / "provisioning" / "alerts.yaml").read_text(encoding="utf-8"))
    rules = document["groups"][0]["rules"]
    assert len(rules) >= 3
    source = (ROOT / "app" / "telemetry.py").read_text(encoding="utf-8")
    for rule in rules:
        expression = rule["data"][0]["model"]["expr"]
        name = expression.split("se_")[1].split("{")[0].split("[")[0].split(")")[0]
        base = name.replace("_seconds_bucket", "").replace("_total", "")
        assert f'"{base}"' in source or f"se_{base}" in source, rule["title"]
    assert Settings().trace_file


def test_telemetry_starts_with_a_collector_address(tmp_path):
    """Regression: the exporter code path once failed only inside the container, where a collector is set."""
    from app.telemetry import Telemetry

    telemetry = Telemetry(str(tmp_path / "t.jsonl"), "http://127.0.0.1:9", ("Alex Arden",))
    with telemetry.span("turn", message="hi"):
        telemetry.count("requests")
        telemetry.info("input blocked", message="Alex Arden S001")
    telemetry.provider.shutdown()
    telemetry.meters.shutdown()
    telemetry.log_provider.shutdown()
    logger = __import__("logging").getLogger("smartenroll")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
