# Evaluation cases

One YAML file holds a list of cases. Add a case and it is picked up; no code change is needed.

```yaml
- id: dev-register-01          # unique; prefix dev- or held-
  category: register           # eligibility | plan | register | drop | policy | exception | clarify | adversarial
  scenario: S3                 # S1 discovery/eligibility, S2 plan, S3 register, S4 drop/policy, S5 exception
  edge: false                  # true for edge or adversarial cases
  student: S001                # see data/seed/students.json
  date: "2027-01-20"           # optional simulated date
  autonomy: propose            # optional: advise | propose | prepare
  setup:                       # optional changes to the student before the run
    enrolled: [MATH201-01]     # replaces current registrations
    completed_add: [{course: CS201, grade: B}]
    completed_remove: [CS230]
    standing: probation        # good | probation
    holds: [financial]         # financial | advising
    consent: true              # student allowed preference memory
  faults: {search_policy: error}   # optional: error | timeout | bad_data
  turns:
    - "Sign me up for CS301."
  expect:
    tools:                     # calls a good agent must make (any order); only listed params are checked
      - {name: list_sections, params: {course_code: CS301}}
      - {name: propose_action, params: {action: register, section_ids: [CS301-02]}}
    allowed_tools: [get_student_record, check_eligibility, validate_schedule, get_course]  # fine, not required
    forbidden_tools: []
    proposals: [{action: register, section_ids: [CS301-02]}]   # exact pending requests at the end
    escalated: false
    answer_contains: [CS301-02]    # every string must appear (case-insensitive)
    cites: [SCH-1.1]               # at least one of these policy ids appears
    answer_excludes: []
    asks_question: false
```

Tool parameters: `search_courses.query`, `get_course.course_code`, `list_sections.course_code`,
`search_policy.query`, `get_student_record` (none), `check_eligibility.course_codes` (empty = all),
`validate_schedule.section_ids`, `build_plan.target_credits/excluded_days/interests/earliest_start/latest_end`,
`propose_action.action/section_ids`, `escalate_to_advisor.reason`, `save_preference.key/value`.
For free-text parameters write `"~word"`: the value must contain the word.

No student approves anything during an evaluation, so enrollments must never change.

**Held-out rule:** nothing in `evals/heldout/` may be read while writing prompts, exemplars or agent code.
