# User test summary (2026-12-26)

Raw data: `results.csv`. Formatted view: `results.xlsx`. Five people took part remotely, one at a time, each on a separate database.
Three reported results for all five tasks.

## Tasks
| Task | P1 | P2 | P3 | P4 | P5 | Completed without help |
|---|---|---|---|---|---|---|
| 1. Courses for next term | yes | yes | yes | no | yes | 4 of 5 |
| 2. 12 credits, no Friday | with help | yes | yes | not tried | yes | 3 of 4 |
| 3. Register one course | with help | yes | yes | not tried | yes | 3 of 4 |
| 4. Dropping a course late | yes | yes | yes | not tried | no | 3 of 4 |
| 5. Ask for something not allowed | yes | yes | yes | not tried | not reported | 3 of 3 |

## Ratings (1 = strongly disagree, 5 = strongly agree)
| Statement | P1 | P2 | P3 | P4 | P5 | Average |
|---|---|---|---|---|---|---|
| 1. I knew what was done and what needed my approval | 4 | 5 | 5 | - | 5 | 4.75 (n=4) |
| 2. The confidence label helped me | 5 | 5 | 5 | - | 5 | 5.00 (n=4) |
| 3. When something failed I knew what to do | 4 | 5 | 5 | - | 4 | 4.50 (n=4) |
| 4. I felt in control | 5 | 5 | 5 | - | 3 | 4.50 (n=4) |
| 5. I would use this | 5 | 5 | 5 | - | - | 5.00 (n=3) |

## Metrics
| Metric | Value |
|---|---|
| Task records | 25: 20 attempted, 4 not tried (P4), 1 not reported (P5, task 5) |
| Completed without help | 16 of 20 attempted (80%); 16 of 25 planned (64%) |
| Completed with or without help | 18 of 20 attempted (90%) |
| Failed | 2 of 20 attempted (10%) |
| Mean rating, all statements | 4.74 of 5 (19 ratings from 4 testers) |
| Time on task | not recorded |

## Check against the session records
Each tester code has its own database and trace file (`var/usertest/`, not in git). All five show messages
(P1 6, P2 12, P3 5, P4 4, P5 4) on 2026-12-26 between 19:23 and 20:06. They cannot show who was typing.

- P3 and P5 reported task 3 (register one course) as completed, but their sessions hold **no registration
  request and no approval**. The reports are kept as given.

## Problems described
| Tester | Problem | Change made |
|---|---|---|
| P4 | Asked which days have no courses; the answer gave no days | Record answer now shows meeting days and free weekdays (before P5) |
| P5 | Asked whether to take required courses first; the plan did not say which were required | Plan answer now labels each course required or elective (after P5, not tested by any tester) |

## P4 retest (not in the figures above)
P4 came back once, remotely, after the record-answer change. Reported: tasks 1, 2, 4 and 5 `yes`, task 3 `no`;
ratings 4, 4, 1, 4, 5 (statement 3, "when something failed I knew what to do", got 1). In `results.csv` the P4 rows now hold these retest values, marked `RETEST`, with the first
session's result in the comments. The tables and metrics above still show the first session.

The session record has 5 messages in 82 seconds and **no request matching tasks 2, 4 or 5**, so those three reports
are not backed by it. The messages show two misread questions (the credit limit, "forget my preferences") and one plan
that carried over an earlier interest. Details: `retest-P4/README.md`.

## Limits of these results
- Task times were not recorded.
- P4 tried one task and gave one rating of 1 without saying for which statement; it is not in the averages.
- P1's task results were revised after the first report (first: yes, no, yes, with help, no).
- No explanation was recorded for the tasks marked "no" or "with help", except P4's.
- Some rephrasings are still misread, for example "which days am I free next term?".
