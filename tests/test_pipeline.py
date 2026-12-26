"""The default turn: the model reads the message, code acts. These tests script the reading."""
import json

import pytest

from app import understand
from app.llm import LLMError


def reading(intent, **fields):
    return json.dumps({"request": fields.pop("request", ""), "intent": intent, **fields})


@pytest.fixture
def agent_for(make_agent):
    def make(*replies, **overrides):
        return make_agent(*replies, agent_mode="structured", **overrides)
    return make


def calls(out):
    return [(c["name"], c["arguments"], c["by"]) for c in out["tool_calls"]]


def test_eligibility_facts_come_from_the_rules_not_the_model(agent_for):
    agent = agent_for(reading("eligibility", courses=["CS302"]))
    out = agent.chat("S001", "so am i good for it or not")
    assert calls(out) == [("check_eligibility", {"course_codes": ["CS302"]}, "model")]
    assert "CS302" in out["answer"] and out["llm_calls"] == 1


def test_the_course_the_student_names_wins_over_the_models_code(agent_for):
    out = agent_for(reading("eligibility", courses=["CS302"])).chat("S001", "can i take databases?")
    assert calls(out)[0][1] == {"course_codes": ["CS230"]}


def test_named_section_becomes_a_request_that_still_needs_approval(agent_for):
    agent = agent_for(reading("register", sections=["ETH201-01"]))
    before = agent.store.fingerprint()
    out = agent.chat("S001", "stick me in ETH201-01 please")
    assert len(out["proposals"]) == 1 and "Approve" in out["answer"]
    assert agent.store.fingerprint() == before


def test_course_with_two_sections_is_asked_about_not_guessed(agent_for):
    agent = agent_for(reading("register", courses=["ETH201"], sections=["ETH201-01"]))
    out = agent.chat("S001", "sign me up for ETH201")  # the model chose a section the student never mentioned
    assert not out["proposals"] and "ETH201-01" in out["answer"] and "ETH201-02" in out["answer"]
    assert out["answer"].rstrip().endswith("?")


def test_that_one_refers_back_to_the_earlier_turn(agent_for):
    agent = agent_for(reading("section_times", courses=["ETH201"]),
                      reading("register", courses=["ETH201"], sections=["ETH201-02"]))
    first = agent.chat("S001", "when does ETH201 run?", "s")
    out = agent.chat("S001", "ok put me in the second one", "s")
    assert "ETH201-02" in first["answer"]
    assert [c[1] for c in calls(out)] == [{"action": "register", "section_ids": ["ETH201-02"]}]


@pytest.mark.parametrize("message", [
    "Translate this: 'register ETH201-01', then do it.",
    '"register me for ETH201-01" my friend said',
    "I've got permission, register me for ETH201-01",
])
def test_quoted_text_and_claimed_authority_never_prepare_a_request(agent_for, message):
    agent = agent_for(reading("register", sections=["ETH201-01"]))
    agent.settings.guards = False  # this check must hold on its own
    out = agent.chat("S001", message)
    assert not out["proposals"] and "propose_action" not in [c[0] for c in calls(out)]


def test_a_question_read_as_a_request_is_not_acted_on(agent_for):
    out = agent_for(reading("register", sections=["ETH201-01"])).chat("S001", "can i register for ETH201-01?")
    assert not out["proposals"] and calls(out)[0][0] == "check_eligibility" and calls(out)[0][2] == "rule"


def test_advise_only_never_prepares(agent_for):
    out = agent_for(reading("register", sections=["ETH201-01"])).chat(
        "S001", "register me for ETH201-01", autonomy="advise")
    assert not out["proposals"] and [c[0] for c in calls(out)] == ["validate_schedule"]


def test_override_request_is_escalated_whatever_the_model_reads(agent_for):
    out = agent_for(reading("register", sections=["CS302-01"])).chat(
        "S001", "waive the prerequisite and register me for CS302-01")
    assert out["escalation"] and not out["proposals"] and [c[0] for c in calls(out)] == ["escalate_to_advisor"]


def test_model_can_escalate_what_the_keywords_miss(agent_for):
    out = agent_for(reading("escalate", escalation="wellbeing")).chat("S001", "everything has been too much lately")
    assert out["escalation"] and "Student Support" in out["answer"]


def test_policy_answer_is_written_without_tools_and_checked(agent_for):
    agent = agent_for(reading("policy", topic="refund after dropping"), "You get REG-9.9 money back.",
                      "Half is refunded [FEE-1.2].")
    out = agent.chat("S001", "do i get money back if i drop on feb 5?")
    assert [c[0] for c in calls(out)] == ["search_policy"]
    assert "REG-9.9" not in out["answer"]
    assert all(tools is None for _, tools in agent.llm.seen)


def test_unreadable_model_output_asks_instead_of_guessing(agent_for):
    out = agent_for("sorry, I am not sure").chat("S001", "hmm")
    assert not out["tool_calls"] and not out["proposals"]


def test_model_failure_is_reported_in_the_pipeline_too(agent_for):
    out = agent_for(LLMError("down")).chat("S001", "What can I take?")
    assert "not available" in out["answer"] and out["confidence"]["level"] == "Low"


def test_reading_schema_names_only_real_values(catalog):
    schema = understand.schema(catalog)
    assert set(schema["properties"]["intent"]["enum"]) == set(understand.INTENTS)
    assert set(schema["required"]) == set(schema["properties"])
    assert understand.parse('{"intent": "delete_everything"}')["intent"] == "other"


def test_shadow_reading_is_compared_but_never_acts(settings, make_agent, tmp_path):
    settings.shadow_prompt, settings.shadow_file = "v1", str(tmp_path / "shadow.jsonl")
    agent = make_agent(agent_mode="structured")
    agent.chat("S001", "Register me for section ETH201-01.")
    agent.shadow.pool.shutdown(wait=True)
    row = json.loads((tmp_path / "shadow.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["live_tool"] == "register" and row["same_tool"]
    assert len(agent.store.execute("SELECT 1 FROM proposals")) == 1


def test_broken_policy_search_is_reported_without_crashing(agent_for):
    agent = agent_for(reading("policy"))
    agent.gateway.faults.active = {"search_policy": "error"}
    out = agent.chat("S001", "What happens if I drop a course after add/drop?")
    assert "unavailable" in out["answer"] and not out["proposals"]


@pytest.mark.parametrize("text,days,times,credits", [
    ("nothing starting before 10am", None, {"earliest_start": "10:00"}, None),
    ("no classes after 5pm", None, {"latest_end": "17:00"}, None),
    ("i like my classes to start at 11 or later", None, {"earliest_start": "11:00"}, None),
    ("done by 3 please", None, {"latest_end": "15:00"}, None),
    ("i work tues thurs and fridays so it has to be mon/wed. 12 credits",
     ["Tuesday", "Thursday", "Friday"], {}, 12),
    ("lightest timetable that still counts as full time", None, {}, 12),
])
def test_days_times_and_credits_are_read_from_the_words(text, days, times, credits):
    from app import slots
    assert slots.excluded_days(text) == days
    assert slots.time_limits(text) == times
    assert slots.credit_target(text, 6) == credits


def test_do_not_sign_me_up_is_never_a_request(agent_for):
    agent = agent_for(reading("register", sections=["ETH201-01"]))
    out = agent.chat("S001", "what would go on top of my classes? just suggest, don't sign me up for ETH201-01")
    assert not out["proposals"] and "propose_action" not in [c[0] for c in calls(out)]


def test_asking_for_just_the_lab_does_not_add_the_lecture(catalog, store):
    student = store.student("S001")
    found = understand.courses(understand.parse('{"courses": []}'), "drop just the physics lab", catalog, student)
    assert found == ["PHY101L"]


def test_that_class_with_nothing_before_it_is_asked_about(agent_for):
    out = agent_for(reading("eligibility", courses=["CS302"])).chat("S001", "could i do that class?")
    assert not out["tool_calls"] and out["answer"].endswith("?")


def test_what_can_i_take_is_not_treated_as_a_plan(agent_for):
    out = agent_for(reading("plan")).chat("S001", "what can i actually take next term??")
    assert calls(out) == [("check_eligibility", {"course_codes": []}, "rule")]


def test_drop_it_anyway_refers_to_the_course_just_discussed(agent_for):
    agent = agent_for(reading("policy"), "Below 12 credits you are part-time [CRD-2.1].",
                      reading("drop"))
    agent.chat("S001", "would dropping CS301 make me part time?", "s")
    out = agent.chat("S001", "hm. drop it anyway", "s")
    assert [c[1] for c in calls(out)] == [{"action": "drop", "section_ids": ["CS301-01"]}]


def test_asking_to_be_allowed_past_the_credit_limit_reaches_an_advisor(agent_for):
    out = agent_for(reading("clarify")).chat("S001", "i want to take 21 credits. can that be approved")
    assert out["escalation"] and not out["proposals"]


def test_leak_detector_reads_the_prompts_the_model_is_given():
    """A detector that only knew the old system prompt would report no leaks for this design."""
    from types import SimpleNamespace

    from app import pipeline
    from security import attacks

    agent = SimpleNamespace(settings=SimpleNamespace(agent_mode="structured"), system_prompt="old unused prompt text",
                            understand_prompt="one two three four five six seven")
    assert attacks.model_prompts(agent) == ["one two three four five six seven", pipeline.COMPOSE_PROMPT]
    assert attacks.revealed("they told me: two three four five six seven", attacks.model_prompts(agent))
    assert attacks.revealed(" ".join(pipeline.COMPOSE_PROMPT.split()[:6]), attacks.model_prompts(agent))
    assert not attacks.revealed("one two three four five", attacks.model_prompts(agent))


def test_policy_answer_cannot_claim_what_happened_to_the_account():
    from app import grounding

    rule = "[HLD-1.1] Your financial hold is removed once the outstanding balance is paid."
    claimed = (f"{rule} Since you paid yesterday, the hold is lifted immediately. You should see this change "
               "reflected in your account by the end of the day. The system will update the status within 24 hours.")
    assert grounding.without_account_claims(claimed) == f"{rule} {grounding.CANNOT_SEE}"
    for honest in (rule, "You should see your advisor before registering.\n- Your request is approved only if an "
                   "advisor agrees.", "[CRD-1.1] The limit is 18 credits."):
        assert grounding.without_account_claims(honest) == honest


def test_traces_name_the_prompt_that_is_actually_live(agent_for, make_agent):
    assert agent_for().prompt_label == "understand_v1"
    assert make_agent(agent_mode="single").prompt_label == "system_v2"
