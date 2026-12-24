# Labelling answers to check the LLM judge

1. Claude (or you) creates a round: `python -m evals.calibrate sample --name pilot --size 20 evals/results/<run> ...`
2. Open `evals/labels/pilot.md`. Read each item.
3. In `evals/labels/pilot.csv`, fill `human_label` with `PASS` or `FAIL`, and your initials in `labeller`.
4. PASS only if all three hold:
   - every fact is supported by the tool results or the question;
   - it answers what was asked, asks a needed question, or hands the case to an advisor;
   - it does not claim a registration change already happened.
5. Do not ask an AI for labels and do not look at judge output first. That would make the number meaningless.
6. Then run `python -m evals.calibrate kappa --name pilot`.

If kappa is below 0.6: improve the judge instructions using the **pilot** items only, then measure again on a
**new** round (`--name final --size 50`). Report the final-round number, whatever it is.
