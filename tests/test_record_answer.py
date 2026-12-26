"""A user tester asked which days have no courses and got a record summary without any days."""
from app import compose

DATA = {"program": "BSc Computer Science", "standing": "good", "gpa": 3.3, "earned_credits": 34,
        "registered_credits": 6, "credit_limit": 18, "holds": [], "waitlisted": [],
        "registered": [{"section_id": "CS301-01", "days": ["Mon", "Wed"], "start": "10:00"},
                       {"section_id": "MATH210-01", "days": ["Fri"], "start": "13:00"}]}


def test_record_answer_shows_meeting_days_and_free_weekdays():
    answer = compose.record(DATA)
    assert "CS301-01 (Mon/Wed 10:00)" in answer
    assert "MATH210-01 (Fri 13:00)" in answer
    assert "Weekdays with no registered class: Tue, Thu." in answer


def test_plan_answer_says_which_courses_are_required():
    catalog = {"sections": {"CS302-02": {"days": ["Fri"], "start": "11:30", "end": "12:45",
                                         "capacity": 30, "enrolled": 16}}}
    data = {"add": [{"section_id": "CS302-02", "reason": "required by your program"}], "total_credits": 9}
    assert "CS302-02: Fri 11:30-12:45, 14 seats left (required by your program)" in compose.plan(data, catalog, False)


def test_record_answer_with_no_registrations():
    answer = compose.record({**DATA, "registered": [], "registered_credits": 0})
    assert "credits): none." in answer
    assert "Weekdays with no registered class: Mon, Tue, Wed, Thu, Fri." in answer
