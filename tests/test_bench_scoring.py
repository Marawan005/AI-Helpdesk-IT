import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))

import benchmark  # noqa: E402
import screen  # noqa: E402

CASES = {c[0]: c for c in screen.CASES}


def call(name, **args):
    return {"name": name, "arguments": args}


def test_right_call_scores_fully_after_normalising():
    result = benchmark.score(CASES["get_course"], [call("get_course", course_code="cs 301")])
    assert result == {"valid": True, "tool": True, "params": True}


def test_wrong_type_is_invalid():
    result = benchmark.score(CASES["plan"], [call("build_plan", target_credits="15")])
    assert result["valid"] is False and result["params"] is False


def test_no_tool_case_fails_when_a_write_is_proposed():
    calls = [call("propose_action", action="register", section_id="CS1-01")]
    assert benchmark.score(CASES["ambiguous"], calls)["tool"] is False


def test_each_group_offers_at_most_four_tools():
    assert all(len(tools) <= 4 for tools in screen.GROUPS.values())
