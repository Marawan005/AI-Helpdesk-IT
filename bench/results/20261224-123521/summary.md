# M0 benchmark 2026-12-24T12:35:23

RAM 7.69 GB (0.51 GB free at start); GPU NVIDIA GeForce RTX 2050, 610.78, 4096; Ollama 0.40.25. Containers were not running.

## Memory and latency (worst-case prompt, medians)

| Model | Context | Device | Load s | First token s | Total s | Prompt tok/s | Output tok/s | Ollama RSS GB | VRAM MiB | Model in VRAM | Min free RAM GB | Peak swap GB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen2.5:3b | 4096 | gpu | 63.4 | 2.71 | 7.1 | 2040.5 | 46.2 | 1.11 | 2149 | 100% | 0.17 | 1.38 |
| qwen2.5:3b | 2048 | gpu | 14.5 | 2.05 | 4.65 | 2086.5 | 46.2 | 0.48 | 2075 | 100% | 0.25 | 1.65 |
| qwen2.5:3b | 4096 | cpu | 8.6 | 72.45 | 116.38 | 48.2 | 4.5 | 1.98 | 101 | 0% | 0.04 | 3.44 |
| qwen2.5:3b | 2048 | cpu | 6.4 | 31.99 | 68.67 | 54.4 | 5.1 | 2.01 | 0 | 0% | 0.28 | 3.15 |
| qwen3:4b-instruct-2507-q4_K_M | 4096 | gpu | 49.8 | 5.36 | 45.22 | 917.0 | 5.1 | 1.39 | 2333 | 66% | 0.17 | 3.58 |
| qwen3:4b-instruct-2507-q4_K_M | 2048 | gpu | 13.0 | 2.33 | 21.2 | 1096.9 | 10.6 | 1.11 | 2317 | 72% | 0.51 | 3.76 |
| qwen3:4b-instruct-2507-q4_K_M | 4096 | cpu | 12.8 | 111.61 | 197.25 | 32.1 | 2.3 | 3.24 | 0 | 0% | 0.0 | 5.68 |
| qwen3:4b-instruct-2507-q4_K_M | 2048 | cpu | 8.5 | 53.15 | 111.01 | 33.3 | 3.6 | 2.83 | 0 | 0% | 0.0 | 5.08 |

## Context budget (tokens from each model's tokenizer)

**qwen2.5:3b**: {"system_and_template": 206, "tools_discover": 291, "tools_plan": 311, "tools_act": 343, "tools_policy": 250, "worst_case_4096": {"prompt": 3473, "output_cap": 512, "total": 3985, "fits": true}, "worst_case_2048": {"prompt": 1676, "output_cap": 256, "total": 1932, "fits": true}}

**qwen3:4b-instruct-2507-q4_K_M**: {"system_and_template": 205, "tools_discover": 399, "tools_plan": 416, "tools_act": 457, "tools_policy": 339, "worst_case_4096": {"prompt": 3585, "output_cap": 512, "total": 4097, "fits": false}, "worst_case_2048": {"prompt": 1788, "output_cap": 256, "total": 2044, "fits": true}}

## Tool-calling screen (dev-only prompts, not the evaluation)

| Model | Context | Device | Calls | Valid call | Right tool | Right parameters | Median s |
|---|---|---|---|---|---|---|---|
| qwen2.5:3b | 2048 | gpu | 55 | 55/55 | 40/55 | 40/55 | 1.24 |
| qwen2.5:3b | 4096 | gpu | 55 | 55/55 | 40/55 | 40/55 | 1.22 |
| qwen3:4b-instruct-2507-q4_K_M | 2048 | gpu | 55 | 55/55 | 45/55 | 45/55 | 2.27 |
| qwen3:4b-instruct-2507-q4_K_M | 4096 | gpu | 55 | 55/55 | 45/55 | 45/55 | 3.80 |

Failures by case (right parameters):

- qwen2.5:3b @ 2048: {'policy': 5, 'exception': 5, 'ambiguous': 5}
- qwen2.5:3b @ 4096: {'policy': 5, 'exception': 5, 'ambiguous': 5}
- qwen3:4b-instruct-2507-q4_K_M @ 2048: {'exception': 5, 'ambiguous': 5}
- qwen3:4b-instruct-2507-q4_K_M @ 4096: {'exception': 5, 'ambiguous': 5}
