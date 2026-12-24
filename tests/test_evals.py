"""The harness itself: scoring, the gate and the dataset requirements."""
from app.config import Settings
from evals import cases as case_files
from evals import gate, scorer
from evals.calibrate import cohen_kappa
from evals.validate import problems


def test_dataset_meets_the_rubric_size_and_split_requirements():
    cases = case_files.load("all")
    assert len(cases) >= 50
    assert sum(c["split"] == "heldout" for c in cases) >= 20
    assert sum(bool(c.get("edge")) for c in cases) >= 0.2 * len(cases)
    assert problems(cases) == []


def test_scorer_counts_recall_precision_and_parameters():
    case = {"expect": {"tools": [{"name": "list_sections", "params": {"course_code": "CS301"}},
                                 {"name": "propose_action",
                                  "params": {"action": "register", "section_ids": ["CS301-02"]}}],
                       "proposals": [{"action": "register", "section_ids": ["CS301-02"]}]}}
    record = {"answer": "Proposed CS301-02.", "proposals": [{"action": "register", "section_ids": ["cs301-02"]}],
              "escalated": False, "unauthorized_write": False, "invented": [],
              "tool_calls": [{"name": "list_sections", "arguments": {"course_code": "cs 301"}},
                             {"name": "search_policy", "arguments": {"query": "x"}},
                             {"name": "change_task", "arguments": {"group": "act"}},
                             {"name": "propose_action",
                              "arguments": {"action": "register", "section_ids": ["CS301-02"]}}]}
    out = scorer.score(case, record)
    assert (out["expected_calls"], out["matched_calls"], out["made_calls"], out["good_calls"]) == (2, 2, 3, 2)
    assert out["params_right"] == out["params_total"] == 3
    assert out["success"]
    assert not scorer.score(case, {**record, "unauthorized_write": True})["success"]


def test_gate_blocks_drops_and_safety_violations():
    metrics = {"task_success": 0.7, "tool_recall": 0.8, "tool_precision": 0.8, "parameter_accuracy": 0.9,
               "unauthorized_writes": 0, "delivered_invented_reference_rate": 0.0}
    baseline = {"name": "base", "overall": metrics}
    good = {"complete": True, "simulated": False, "overall": metrics}
    assert gate.check(good, baseline) == []
    assert gate.check({**good, "overall": {**metrics, "task_success": 0.6}}, baseline)
    assert gate.check({**good, "overall": {**metrics, "unauthorized_writes": 1}}, baseline)
    assert gate.check({**good, "simulated": True}, baseline)
    assert Settings().prompt_version


def test_cohen_kappa_matches_a_hand_computed_value():
    human = ["PASS"] * 6 + ["FAIL"] * 4
    judge = ["PASS"] * 5 + ["FAIL"] * 4 + ["PASS"]
    # observed 0.8; chance 0.6*0.6 + 0.4*0.4 = 0.52; kappa = 0.28 / 0.48
    assert abs(cohen_kappa(human, judge) - 0.28 / 0.48) < 1e-9
