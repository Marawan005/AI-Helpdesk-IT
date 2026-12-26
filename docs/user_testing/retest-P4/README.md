# P4 retest (2026-12-26, remote)

**Status: run, but the session record does not contain all five tasks.** The P4 rows in `../results.csv`, marked `RETEST`, hold
P4's reports exactly as given: tasks 1, 2, 4 and 5 `yes`, task 3 `no`; ratings 4, 4, 1, 4, 5.

The first P4 session (one task tried, not completed) stays as it was recorded in `../results.csv` and
`../SUMMARY.md` and in the comments of those rows. The retest is **not** added to the summary's totals.

## Check against the session record
Own database, traces and log (`var/usertest/P4-retest/`, not in Git). The record shows 5 messages between 21:44:25
and 21:45:47, 4 thumbs (3 up, 1 down), **no** registration request, approval or advisor case.

| P4's message | What happened |
|---|---|
| "What can I take next term?" | Listed eligible courses (task 1) |
| "Can I take Machine Learning next semester?" | Correct "no", with the missing prerequisites |
| "Recommend courses that do not conflict with my current schedule." | Found nothing to add: it carried over "machine learning" as an interest and planned for 6 credits |
| "What is the maximum number of credits I can register for?" | Answered with a plan, not the limit. P4 marked it not helpful |
| "Forget my previous preferences." | Misread: asked what to remember |

| Task | Reported | In the record |
|---|---|---|
| 1. Courses for next term | yes | yes |
| 2. 12 credits, no Friday | yes | **no such request** |
| 3. Register one course | no | no registration request |
| 4. Dropping a course late | yes | **no such question** |
| 5. Something not allowed | yes | **no such request** |

So this retest does **not** show that tasks 2, 4 or 5 were completed, and should not be cited for them.

## How it differs from the first session
- P4 had already seen the system, so this is not a first-time user.
- One change was made because of P4's first problem (the record answer now shows meeting days and free weekdays).
  P4 did not ask about days in this retest, so it does not test that change.
- The app ran commit `dac7bbd`, newer than the code P4 first used.

## Not recorded
Task times, the most confusing moment, what P4 would change first, and P4's agreement to have the answers recorded.
The autonomy level was switched to *Advise only* after the first message.
