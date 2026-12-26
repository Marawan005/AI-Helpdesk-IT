# Regression gate, real model (laptop, `qwen3:4b-instruct-2507-q4_K_M`, 2026-12-26)

15 development cases (`evals/smoke.txt`) x 5 runs, compared with `evals/baseline.json`.

| Folder | What ran | Gate |
|---|---|---|
| `baseline/` | the code in the repository; this run set the baseline | passes (task success 1.00) |
| `injected-regression/` | the same code with `LLM_MAX_OUTPUT=24`, which cuts off the model's reading of a message | **fails**, exit 1 (task success 0.48) |

Recompute either one without a model:
```powershell
.\.venv\Scripts\python -m evals.gate docs\evidence\gate\injected-regression
```
These are development cases that informed fixes, so 1.00 is a regression reference and says nothing about new
questions. These runs were on the laptop. What CI itself reports is on the repository's Actions page.
`../gate-demo.txt` is the same demonstration for the previous design (a broken system prompt).
