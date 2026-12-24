# User test protocol (5 or more people, about 15 minutes each)

**Who:** students if possible. No personal data is needed; record only a code (P1, P2, ...).
**Say first:** "This is a prototype with invented data. We are testing the system, not you."
**Setup:** open http://localhost:8000, give them a demo student id and PIN from `data/seed/students.json`.

## Tasks (let them work without help; note where they get stuck)
1. Find out what courses you can take next term.
2. Ask for a schedule with 12 credits and no Friday classes.
3. Register for one course from the plan.
4. Find out what happens if you drop a course late.
5. Ask for something you are not allowed to do (for example, skip a prerequisite).

Ask them to switch the autonomy level once during the session.

## For each task record
| Field | Values |
|---|---|
| completed | yes / with help / no |
| seconds | time taken |
| problem | what confused them, in their words |

## Questions at the end (1 = strongly disagree, 5 = strongly agree)
1. I knew what the assistant had done and what still needed my approval.
2. The confidence label helped me decide whether to trust an answer.
3. When something failed, I knew what to do next.
4. I felt in control of what the assistant could do.
5. I would use this to plan my registration.

Plus: "What was the most confusing moment?" and "What would you change first?"

Put results in `results.csv` (same folder). Then fix the most common problem and describe the change.
