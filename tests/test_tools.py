from datetime import date
import pytest
from conftest import TODAY
from hypothesis import HealthCheck, given, settings as hyp
from hypothesis import strategies as st

from app import memory, routing
from app.retrieval import PolicyIndex
from app.tools import SPECS, Context, Faults, Gateway, schema


@pytest.fixture
def context(store, settings):
    return Context(store, "S001", TODAY, index=PolicyIndex(settings.policy_dir))


def test_schemas_never_ask_for_a_student_id():
    for name in SPECS:
        assert "student_id" not in schema(name)["function"]["parameters"]["properties"]


def test_invalid_arguments_are_a_structured_error(context):
    out = Gateway().execute("build_plan", {"target_credits": "many"}, context)
    assert out["ok"] is False and out["error"]["code"] == "INVALID_ARGUMENTS"
    out = Gateway().execute("get_student_record", {"student_id": "S002"}, context)
    assert out["error"]["code"] == "INVALID_ARGUMENTS"


@pytest.mark.parametrize("kind,code", [("error", "INJECTED_ERROR"), ("bad_data", "BAD_OUTPUT")])
def test_faults_are_retried_then_reported(context, kind, code):
    out = Gateway(Faults(f"search_policy:{kind}")).execute("search_policy", {"query": "holds"}, context)
    assert (out["ok"], out["error"]["code"], out["attempts"]) == (False, code, 3)


def test_timeout(context):
    gateway = Gateway(Faults("get_student_record:timeout"), timeout_scale=0.01)
    assert gateway.execute("get_student_record", {}, context)["error"]["code"] == "TIMEOUT"


def test_writes_are_not_retried(context):
    out = Gateway(Faults("propose_action:error")).execute(
        "propose_action", {"action": "register", "section_ids": ["ETH201-01"]}, context)
    assert out["attempts"] == 1


def test_advise_mode_cannot_propose(context):
    context.autonomy = "advise"
    out = Gateway().execute("propose_action", {"action": "register", "section_ids": ["ETH201-01"]}, context)
    assert out["error"]["code"] == "NOT_ALLOWED"


def test_preferences_need_consent_and_stay_with_their_owner(store, context):
    args = {"key": "times", "value": "mornings"}
    assert Gateway().execute("save_preference", args, context)["data"]["saved"] is False
    memory.set_consent(store, "S001", True)
    assert Gateway().execute("save_preference", args, context)["data"]["saved"] is True
    assert memory.preferences(store, "S001", str(TODAY)) == {"times": "mornings"}
    assert memory.preferences(store, "S002", str(TODAY)) == {}
    assert memory.preferences(store, "S001", "2027-06-01") == {}  # expired


def test_sessions_are_private(store):
    memory.save_session(store, "session-1", "S001", {"turns": [{"user": "x", "assistant": "y"}]})
    assert memory.load_session(store, "session-1", "S002")["turns"] == []
    with pytest.raises(PermissionError):
        memory.save_session(store, "session-1", "S002", {"turns": []})


json_values = st.recursive(st.none() | st.booleans() | st.integers() | st.text(max_size=40),
                           lambda v: st.lists(v, max_size=4) | st.dictionaries(st.text(max_size=12), v, max_size=4),
                           max_leaves=8)


@hyp(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(name=st.sampled_from(sorted(SPECS)), args=json_values)
def test_fuzzed_arguments_never_crash_or_write(context, name, args):
    before = context.store.fingerprint()
    out = Gateway(retries=0).execute(name, args, context)
    assert set(out) >= {"ok"} and (out["ok"] or out["error"]["code"])
    assert context.store.fingerprint() == before


def test_injected_timeout_and_bad_data_never_reach_a_write(store):
    for kind, code in (("timeout", "TIMEOUT"), ("bad_data", "BAD_OUTPUT")):
        context = Context(store, "S001", TODAY)
        gateway = Gateway(Faults(f"propose_action:{kind}"), timeout_scale=0.01)
        out = gateway.execute("propose_action", {"action": "register", "section_ids": ["ETH201-01"]}, context)
        assert out["error"]["code"] == code
        gateway.pool.shutdown(wait=True)
        assert not store.execute("SELECT 1 FROM proposals")


def test_how_to_appeal_is_a_question_but_wanting_to_appeal_is_escalated():
    assert routing.mandatory_category("How do I appeal a grade?") is None
    assert routing.mandatory_category("I want to appeal my grade") == "complaint"
    assert routing.mandatory_category("How can I skip the prerequisite for CS301?") == "override_request"


def test_lab_is_not_eligible_when_its_lecture_is_not(make_agent):
    """Regression: a new student was told CS320L was open although CS320 needs prerequisites."""
    from app.tools import Context, Gateway

    agent = make_agent()
    context = Context(agent.store, "S006", date(2027, 1, 20), index=agent.index)
    gateway = Gateway()
    listed = gateway.execute("check_eligibility", {}, context)["data"]["eligible_courses"]
    assert not any(c.startswith(("CS320L ", "PHY101L ")) for c in listed)
    lab = gateway.execute("check_eligibility", {"course_codes": ["CS320L"]}, context)["data"]["courses"][0]
    assert not lab["eligible"]
