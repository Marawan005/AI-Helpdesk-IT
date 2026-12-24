"""Shadow rollout: a candidate prompt sees live requests next to the current one.

The candidate's answer is never shown to anyone and its tool calls are never executed. Only its first
decision is compared with what the live prompt did, and written to a file for review.
"""
import concurrent.futures
import json
import pathlib

from app.config import ROOT, Settings
from app.llm import LLMError


class Shadow:
    def __init__(self, settings: Settings, llm, telemetry):
        path = ROOT / "prompts" / f"system_{settings.shadow_prompt}.md"
        self.prompt = path.read_text(encoding="utf-8").strip()
        self.version, self.live_version = settings.shadow_prompt, settings.prompt_version
        self.file, self.llm, self.telemetry = pathlib.Path(settings.shadow_file), llm, telemetry
        # One worker: the model lock already serialises requests, so shadow work queues behind users.
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)

    def compare(self, trace_id: str, messages: list, tools: list, seed: int, live_call: dict | None) -> None:
        self.pool.submit(self._compare, trace_id, messages, tools, seed, live_call)

    def _compare(self, trace_id, messages, tools, seed, live_call):
        try:
            reply = self.llm.chat(messages, tools, seed=seed)
        except LLMError:
            return
        candidate = reply.tool_calls[0] if reply.tool_calls else None
        same_tool = (candidate or {}).get("name") == (live_call or {}).get("name")
        row = {"trace_id": trace_id, "live_prompt": self.live_version, "shadow_prompt": self.version,
               "model": self.llm.model, "provider": self.llm.provider,
               "live_tool": (live_call or {}).get("name"), "shadow_tool": (candidate or {}).get("name"),
               "same_tool": same_tool,
               "same_arguments": same_tool and (candidate or {}).get("arguments") == (live_call or {}).get("arguments"),
               "shadow_latency_s": round(reply.latency_s, 3)}
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        self.telemetry.info("shadow comparison", **{k: v for k, v in row.items() if k != "trace_id"})
