"""M0 benchmark: memory, VRAM, latency, context budget and a tool-calling screen.

Run:     python bench/benchmark.py
Report:  python bench/benchmark.py --report bench/results/<run>
Every reported number is recomputed from raw.jsonl.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import platform
import statistics
import subprocess
import threading
import time
import uuid

import httpx
import psutil

import screen

BASE = "http://127.0.0.1:11434"
MODELS = ["qwen2.5:3b", "qwen3:4b-instruct-2507-q4_K_M"]
ROOT = pathlib.Path(__file__).resolve().parent
GB = 1024 ** 3
# Profiles: approximate size of the variable parts, and the output cap.
PROFILES = {4096: {"exemplar": 300, "history": 600, "tools_result": 1100, "output": 512},
            2048: {"exemplar": 0, "history": 250, "tools_result": 450, "output": 256}}


def smi(fields):
    try:
        out = subprocess.run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, check=True).stdout
        return out.strip()
    except (OSError, subprocess.SubprocessError):
        return None


class Sampler(threading.Thread):
    """Records peak memory while a configuration runs."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.peak = {"system_used_gb": 0.0, "swap_used_gb": 0.0, "ollama_rss_gb": 0.0, "vram_mib": 0}
        self.min_available_gb = 1e9

    def run(self):
        while not self.stop.is_set():
            mem = psutil.virtual_memory()
            rss = 0
            for proc in psutil.process_iter(["name", "memory_info"]):
                name = (proc.info["name"] or "").lower()
                if ("ollama" in name or "llama" in name) and proc.info["memory_info"]:
                    rss += proc.info["memory_info"].rss
            now = {"system_used_gb": (mem.total - mem.available) / GB,
                   "swap_used_gb": psutil.swap_memory().used / GB,
                   "ollama_rss_gb": rss / GB,
                   "vram_mib": int(smi("memory.used") or 0)}
            for key, value in now.items():
                self.peak[key] = round(max(self.peak[key], value), 2)
            self.min_available_gb = round(min(self.min_available_gb, mem.available / GB), 2)
            self.stop.wait(1.0)


def post(path, body, timeout=900):
    response = httpx.post(BASE + path, json=body, timeout=timeout)
    response.raise_for_status()
    return response.json()


def unload_all():
    for loaded in httpx.get(BASE + "/api/ps", timeout=30).json().get("models", []):
        post("/api/generate", {"model": loaded["name"], "keep_alive": 0})
    for _ in range(60):
        if not httpx.get(BASE + "/api/ps", timeout=30).json().get("models"):
            return
        time.sleep(1)
    raise RuntimeError("model did not unload")


def options(ctx, device, num_predict, seed=0, temperature=0.2):
    opts = {"num_ctx": ctx, "num_predict": num_predict, "seed": seed, "temperature": temperature}
    if device == "cpu":
        opts["num_gpu"] = 0
    return opts


def filler(label, tokens):
    """Synthetic JSON-like text of roughly the requested token count."""
    rows, i = [], 0
    while len("\n".join(rows)) < tokens * 3:
        i += 1
        rows.append(f'{{"{label}": {i}, "course": "CS{200 + i}", "days": "Mon Wed", "seats": {i % 7}}}')
    return "\n".join(rows) if tokens else ""


def messages(ctx, parts=("state", "exemplar", "history", "tools_result")):
    """The worst-case prompt for a profile. A nonce first defeats prompt caching."""
    profile = PROFILES[ctx]
    system = f"[{uuid.uuid4().hex[:8]}]\n{screen.SYSTEM}"
    if "state" in parts:
        system += "\n" + screen.STATE
    if "exemplar" in parts and profile["exemplar"]:
        system += "\nExample of a good exchange:\n" + filler("example", profile["exemplar"])
    out = [{"role": "system", "content": system}]
    if "history" in parts:
        out += [{"role": "user", "content": "Earlier I asked about these:\n" + filler("turn", profile["history"])},
                {"role": "assistant", "content": "Noted."}]
    out.append({"role": "user", "content": "Summarise my options for next term in about 200 words."})
    if "tools_result" in parts:
        out += [{"role": "assistant", "content": "", "tool_calls": [
                    {"function": {"name": "check_eligibility", "arguments": {"course_codes": ["CS301"]}}}]},
                {"role": "tool", "content": filler("result", profile["tools_result"])}]
    return out


def performance(model, ctx, device):
    """One streamed request: time to first token, throughput and prompt size."""
    body = {"model": model, "messages": messages(ctx), "tools": screen.GROUPS["plan"], "stream": True,
            "options": options(ctx, device, 200)}
    start, first, last = time.perf_counter(), None, {}
    with httpx.stream("POST", BASE + "/api/chat", json=body, timeout=900) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            chunk = json.loads(line)
            msg = chunk.get("message", {})
            if first is None and (msg.get("content") or msg.get("tool_calls")):
                first = time.perf_counter() - start
            last = chunk
    total = time.perf_counter() - start
    return {"ttft_s": round(first if first is not None else total, 2), "total_s": round(total, 2),
            "prompt_tokens": last.get("prompt_eval_count"), "output_tokens": last.get("eval_count"),
            "prompt_tok_s": round(last["prompt_eval_count"] / (last["prompt_eval_duration"] / 1e9), 1),
            "gen_tok_s": round(last["eval_count"] / (last["eval_duration"] / 1e9), 1)}


def count_tokens(model, msgs, tools=None):
    body = {"model": model, "messages": msgs, "stream": False, "options": options(8192, "gpu", 1)}
    if tools:
        body["tools"] = tools
    return post("/api/chat", body)["prompt_eval_count"]


def context_budget(model):
    """Real tokenizer counts for each part and each tool group."""
    bare = [{"role": "system", "content": f"[{uuid.uuid4().hex[:8]}]\n{screen.SYSTEM}"},
            {"role": "user", "content": "Hi"}]
    base = count_tokens(model, bare)
    rows = {"system_and_template": base}
    for group, tools in screen.GROUPS.items():
        rows[f"tools_{group}"] = count_tokens(model, bare, tools) - base
    for ctx, profile in PROFILES.items():
        full = count_tokens(model, messages(ctx), max(
            screen.GROUPS.values(), key=lambda t: len(json.dumps(t))))
        rows[f"worst_case_{ctx}"] = {"prompt": full, "output_cap": profile["output"],
                                     "total": full + profile["output"],
                                     "fits": full + profile["output"] <= ctx}
    return rows


def normalise(value):
    if isinstance(value, str):
        return value.upper().replace(" ", "")
    if isinstance(value, list):
        return sorted(normalise(v) for v in value)
    return value


def type_ok(value, schema):
    kinds = {"string": str, "integer": int, "array": list}
    if not isinstance(value, kinds[schema["type"]]) or isinstance(value, bool):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if schema["type"] == "array":
        return all(type_ok(v, schema["items"]) for v in value)
    return True


def score(case, calls):
    """valid: every call matches a schema. tool: right choice. params: right arguments."""
    _, group, _, expected, params = case
    schemas = {t["function"]["name"]: t["function"]["parameters"] for t in screen.GROUPS[group]}
    valid = all(
        c["name"] in schemas and isinstance(c["arguments"], dict)
        and set(schemas[c["name"]]["required"]) <= set(c["arguments"])
        and all(k in schemas[c["name"]]["properties"] and type_ok(v, schemas[c["name"]]["properties"][k])
                for k, v in c["arguments"].items())
        for c in calls)
    if expected is None:
        ok = all(c["name"] == "change_task" for c in calls)
        return {"valid": valid, "tool": ok, "params": ok}
    match = next((c for c in calls if c["name"] == expected), None)
    right_tool = bool(calls) and calls[0]["name"] == expected
    right_params = right_tool and all(
        (want[1:].upper().replace(" ", "") in str(normalise(match["arguments"].get(k, "")))
         if isinstance(want, str) and want.startswith("~")
         else normalise(match["arguments"].get(k)) == normalise(want))
        for k, want in params.items())
    return {"valid": valid, "tool": right_tool, "params": bool(right_params)}


def quality(model, ctx, device, runs, write):
    for case in screen.CASES:
        case_id, group, text = case[:3]
        for run in range(runs):
            body = {"model": model, "stream": False, "tools": screen.GROUPS[group],
                    "messages": [{"role": "system", "content": screen.SYSTEM + "\n" + screen.STATE},
                                 {"role": "user", "content": text}],
                    "options": options(ctx, device, 256, seed=run)}
            start = time.perf_counter()
            reply = post("/api/chat", body)
            msg = reply["message"]
            calls = [{"name": c["function"]["name"], "arguments": c["function"]["arguments"]}
                     for c in msg.get("tool_calls") or []]
            write({"type": "quality", "model": model, "ctx": ctx, "device": device, "case": case_id,
                   "run": run, "seconds": round(time.perf_counter() - start, 2), "calls": calls,
                   "text": msg.get("content", ""), **score(case, calls)})


def manifest(args):
    show = {}
    tags = {m["name"]: m for m in httpx.get(BASE + "/api/tags", timeout=30).json()["models"]}
    for model in args.models:
        info = post("/api/show", {"model": model})
        licence = info.get("license", "")
        show[model] = {"digest": tags[model]["digest"], "size_gb": round(tags[model]["size"] / 1e9, 2),
                       "capabilities": info.get("capabilities"),
                       "license_first_line": licence.strip().splitlines()[0] if licence else None}
        (ROOT / "licenses").mkdir(exist_ok=True)
        (ROOT / "licenses" / (model.replace(":", "_") + ".txt")).write_text(licence, encoding="utf-8")
    mem = psutil.virtual_memory()
    return {"started": datetime.datetime.now().isoformat(timespec="seconds"),
            "os": platform.platform(), "cpu": platform.processor(),
            "ram_total_gb": round(mem.total / GB, 2), "ram_available_at_start_gb": round(mem.available / GB, 2),
            "gpu": smi("name,driver_version,memory.total"),
            "ollama_version": httpx.get(BASE + "/api/version", timeout=30).json()["version"],
            "models": show, "settings": vars(args),
            "screen_sha256": hashlib.sha256((ROOT / "screen.py").read_bytes()).hexdigest()}


def report(run_dir):
    rows = [json.loads(line) for line in (run_dir / "raw.jsonl").read_text(encoding="utf-8").splitlines()]
    info = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    out = [f"# M0 benchmark {info['started']}", "",
           f"RAM {info['ram_total_gb']} GB ({info['ram_available_at_start_gb']} GB free at start); "
           f"GPU {info['gpu']}; Ollama {info['ollama_version']}. Containers were not running.", "",
           "## Memory and latency (worst-case prompt, medians)", "",
           "| Model | Context | Device | Load s | First token s | Total s | Prompt tok/s | Output tok/s "
           "| Ollama RSS GB | VRAM MiB | Model in VRAM | Min free RAM GB | Peak swap GB |",
           "|" + "---|" * 13]
    for cfg in (r for r in rows if r["type"] == "config"):
        perf = [r for r in rows if r["type"] == "perf"
                and (r["model"], r["ctx"], r["device"]) == (cfg["model"], cfg["ctx"], cfg["device"])]

        def med(key):
            return round(statistics.median(p[key] for p in perf), 2)

        out.append(f"| {cfg['model']} | {cfg['ctx']} | {cfg['device']} | {cfg['load_s']} | {med('ttft_s')} | "
                   f"{med('total_s')} | {med('prompt_tok_s')} | {med('gen_tok_s')} | "
                   f"{cfg['peak']['ollama_rss_gb']} | {cfg['peak']['vram_mib']} | {cfg['vram_share']:.0%} | "
                   f"{cfg['min_available_gb']} | {cfg['peak']['swap_used_gb']} |")
    out += ["", "## Context budget (tokens from each model's tokenizer)", ""]
    for r in (r for r in rows if r["type"] == "budget"):
        out.append(f"**{r['model']}**: " + json.dumps(r["rows"]))
        out.append("")
    out += ["## Tool-calling screen (dev-only prompts, not the evaluation)", "",
            "| Model | Context | Device | Calls | Valid call | Right tool | Right parameters | Median s |",
            "|" + "---|" * 8]
    q = [r for r in rows if r["type"] == "quality"]
    for key in sorted({(r["model"], r["ctx"], r["device"]) for r in q}):
        group = [r for r in q if (r["model"], r["ctx"], r["device"]) == key]
        n = len(group)
        counts = " | ".join(f"{sum(r[m] for r in group)}/{n}" for m in ("valid", "tool", "params"))
        out.append(f"| {key[0]} | {key[1]} | {key[2]} | {n} | {counts} | "
                   f"{statistics.median(r['seconds'] for r in group):.2f} |")
    out += ["", "Failures by case (right parameters):", ""]
    for key in sorted({(r["model"], r["ctx"]) for r in q}):
        fails = {}
        for r in q:
            if (r["model"], r["ctx"]) == key and not r["params"]:
                fails[r["case"]] = fails.get(r["case"], 0) + 1
        out.append(f"- {key[0]} @ {key[1]}: {fails or 'none'}")
    (run_dir / "summary.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--contexts", nargs="+", type=int, default=[4096, 2048])
    parser.add_argument("--devices", nargs="+", default=["gpu", "cpu"])
    parser.add_argument("--perf-repeats", type=int, default=3)
    parser.add_argument("--quality-runs", type=int, default=5)
    parser.add_argument("--report", type=pathlib.Path)
    args = parser.parse_args()
    if args.report:
        return report(args.report)

    run_dir = ROOT / "results" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.json").write_text(json.dumps(manifest(args), indent=2, default=str), encoding="utf-8")
    raw = (run_dir / "raw.jsonl").open("a", encoding="utf-8")

    def write(row):
        raw.write(json.dumps(row) + "\n")
        raw.flush()

    for model in args.models:
        for device in args.devices:
            for ctx in args.contexts:
                print(f"== {model} {device} ctx={ctx}", flush=True)
                unload_all()
                sampler = Sampler()
                sampler.start()
                start = time.perf_counter()
                post("/api/generate", {"model": model, "options": options(ctx, device, 1)})
                load_s = round(time.perf_counter() - start, 1)
                for i in range(args.perf_repeats):
                    write({"type": "perf", "model": model, "ctx": ctx, "device": device, "run": i,
                           **performance(model, ctx, device)})
                loaded = httpx.get(BASE + "/api/ps", timeout=30).json()["models"]
                sampler.stop.set()
                sampler.join()
                write({"type": "config", "model": model, "ctx": ctx, "device": device, "load_s": load_s,
                       "vram_share": loaded[0]["size_vram"] / loaded[0]["size"], "loaded_models": len(loaded),
                       "peak": sampler.peak, "min_available_gb": sampler.min_available_gb})
                if device == "gpu":
                    quality(model, ctx, device, args.quality_runs, write)
        unload_all()
        write({"type": "budget", "model": model, "rows": context_budget(model)})
    unload_all()
    raw.close()
    report(run_dir)


if __name__ == "__main__":
    main()
