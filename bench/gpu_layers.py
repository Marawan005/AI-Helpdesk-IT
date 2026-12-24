"""Measures the effect of forcing all layers onto the GPU (Ollama option num_gpu). Saves raw numbers.

  python bench/gpu_layers.py
"""
import datetime
import json
import pathlib
import subprocess
import time

import httpx

BASE = "http://127.0.0.1:11434"
MODELS = ["qwen2.5:3b", "qwen3:4b-instruct-2507-q4_K_M"]


def run(command):
    return subprocess.run(command, capture_output=True, text=True, timeout=30).stdout.strip()


def unload():
    for model in MODELS:
        httpx.post(f"{BASE}/api/generate", json={"model": model, "keep_alive": 0}, timeout=120)
    time.sleep(5)


def main():
    prompt = "Explain course registration rules. " * 250
    rows = []
    for model in MODELS:
        for extra in ({}, {"num_gpu": 99}):
            unload()
            data = httpx.post(f"{BASE}/api/chat", timeout=600, json={
                "model": model, "stream": False, "keep_alive": "5m",
                "messages": [{"role": "user", "content": prompt}],
                "options": {"num_ctx": 4096, "num_predict": 100, "seed": 0, **extra}}).json()
            loaded = httpx.get(f"{BASE}/api/ps", timeout=30).json()["models"][0]
            rows.append({"model": model, "options": extra or "default",
                         "output_tok_s": round(data["eval_count"] / data["eval_duration"] * 1e9, 1),
                         "prompt_tok_s": round(data["prompt_eval_count"] / data["prompt_eval_duration"] * 1e9),
                         "load_s": round(data["load_duration"] / 1e9, 1),
                         "share_in_vram": round(loaded["size_vram"] / loaded["size"], 2),
                         "vram_used_mib": run(["nvidia-smi", "--query-gpu=memory.used",
                                               "--format=csv,noheader,nounits"])})
            print(rows[-1], flush=True)
    unload()
    out = pathlib.Path(__file__).parent / "results" / f"gpu_layers_{datetime.datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(out)


if __name__ == "__main__":
    main()
