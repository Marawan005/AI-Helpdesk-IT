# Judge labelling evidence

| Round | Items | Human PASS | Judge PASS | Raw agreement | Cohen's kappa |
|---|---|---|---|---|---|
| final (report this) | 50 | 18 | 31 | 0.58 | **0.213** |
| pilot, revised instructions | 20 | 8 | 12 | 0.70 | 0.423 |

Target: 0.60, **missed**. Files: `*.csv` human labels, `*.items.jsonl` / `*.md` what was labelled,
`*.kappa.json` judge verdicts and scores. `pilot.kappa-before-revision.json` (0.068) and
`pilot.kappa-revision1.json` are earlier judge instructions on the same pilot items. `superseded/` keeps the label
history. `pilot2.*` was prepared and never labelled, so it is not committed.

## How it was done
- One labeller: the student. No second labeller, so human-to-human agreement is unknown.
- The judge instructions were revised using the pilot items only, frozen, and then run once on the final items,
  after all 50 human labels were recorded. No judge verdict was shown to the labeller before that.

The final items are 25 answers from `release-dev` (human PASS 10) and 25 from `model-qwen25` (human PASS 8),
both recorded before the post-user-test answer changes. This is not a pass rate for the current code.

## AI involvement
- An AI assistant (Claude Code) built the sheets, displayed the items in chat (long tool results condensed),
  typed the labeller's decisions into the CSV files, ran the judge, and **wrote the revised judge instructions**.
- The labeller supplied every PASS or FAIL. For the pilot they first said some labels had AI assistance and later
  said none had (`superseded/README.md`). For the final round they said they would provide independent labels.
- Independence of the labels rests on the labeller's statement. It cannot be checked from the repository.
