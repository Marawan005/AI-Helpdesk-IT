"""The model provider interface. Select a provider with LLM_PROVIDER; nothing else changes.

A cloud provider can be added as one more class with the same chat() method.
The mock is for infrastructure tests only: its output says nothing about model quality.
"""
import json
import re
import threading
import time
from dataclasses import dataclass, field

import httpx

from app.config import Settings


class LLMError(Exception):
    pass


@dataclass
class Reply:
    content: str
    tool_calls: list[dict] = field(default_factory=list)
    prompt_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    queue_s: float = 0.0
    truncated: bool = False


def estimate_tokens(messages: list[dict], tools: list[dict] | None) -> int:
    """Conservative: about 3.3 characters per token for English and JSON."""
    return int((len(json.dumps(messages)) + len(json.dumps(tools or []))) / 3.3)


def fit(messages: list[dict], tools: list[dict] | None, budget: int) -> tuple[list[dict], bool]:
    """Shrink the prompt to the budget: oldest history first, then long tool results.

    Ollama would otherwise silently drop the start of the prompt, including the instructions.
    """
    messages, changed = [dict(m) for m in messages], False
    last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
    while estimate_tokens(messages, tools) > budget and last_user > 1:
        del messages[1]
        last_user -= 1
        changed = True
    limit = 1600
    while estimate_tokens(messages, tools) > budget and limit >= 200:
        for m in messages:
            if m["role"] == "tool" and len(m["content"]) > limit:
                m["content"] = m["content"][:limit] + " ...(shortened)"
                changed = True
        limit //= 2
    return messages, changed


class OllamaLLM:
    provider = "ollama"
    lock = threading.Lock()  # one request at a time: the hardware serves one model

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = settings.llm_model
        self.client = httpx.Client(base_url=settings.ollama_url, timeout=settings.llm_timeout)

    def chat(self, messages: list[dict], tools: list[dict] | None = None, seed: int = 0,
             format: dict | None = None) -> Reply:
        """`format` is a JSON schema the reply is constrained to."""
        s = self.settings
        messages, truncated = fit(messages, tools, s.num_ctx - s.max_output)
        body = {"model": self.model, "messages": messages, "stream": False, "keep_alive": "30m",
                "options": {"num_ctx": s.num_ctx, "num_predict": s.max_output,
                            "temperature": s.temperature, "seed": seed}}
        if s.num_gpu:
            body["options"]["num_gpu"] = int(s.num_gpu)
        if tools:
            body["tools"] = tools
        if format:
            body["format"] = format
        queued = time.perf_counter()
        with self.lock:
            start = time.perf_counter()
            data = self._post(body)
        message = data.get("message") or {}
        calls = []
        for call in message.get("tool_calls") or []:
            function = call.get("function") or {}
            calls.append({"name": function.get("name", ""), "arguments": function.get("arguments") or {}})
        content = re.sub(r"<think>.*?</think>", "", message.get("content") or "", flags=re.S).strip()
        return Reply(content, calls, data.get("prompt_eval_count", 0), data.get("eval_count", 0),
                     time.perf_counter() - start, start - queued, truncated)

    def _post(self, body: dict) -> dict:
        for attempt in range(3):
            try:
                response = self.client.post("/api/chat", json=body)
                if response.status_code < 500:
                    response.raise_for_status()
                    return response.json()
                reason = f"HTTP {response.status_code}"
            except httpx.TimeoutException as exc:  # not retried: it would double a long wait
                raise LLMError("the model timed out") from exc
            except (httpx.HTTPError, ValueError) as exc:
                reason = str(exc)
            time.sleep(1 + attempt)
        raise LLMError(f"the model is unavailable: {reason}")


class MockLLM:
    """Keyword-scripted stand-in for plumbing, fault and load tests. Never used for quality."""
    provider = "mock"

    def __init__(self, settings: Settings | None = None):
        self.model = "mock"

    def chat(self, messages: list[dict], tools: list[dict] | None = None, seed: int = 0,
             format: dict | None = None) -> Reply:
        if format:
            latest = messages[-1]["content"].rsplit("Latest message: ", 1)[-1]
            return Reply(json.dumps(self._read(latest)), prompt_tokens=100, output_tokens=30, latency_s=0.01)
        offered = {t["function"]["name"] for t in tools or []}
        last = messages[-1]
        if last["role"] == "tool":
            return Reply(f"MOCK reply based on the result of {last.get('tool_name', 'a tool')}.",
                         prompt_tokens=100, output_tokens=20, latency_s=0.01)
        text = next(m["content"] for m in reversed(messages) if m["role"] == "user")
        call = self._pick(text, offered)
        if call:
            return Reply("", [call], prompt_tokens=100, output_tokens=15, latency_s=0.01)
        return Reply("MOCK reply: how can I help?", prompt_tokens=80, output_tokens=8, latency_s=0.01)

    @staticmethod
    def _read(text: str) -> dict:
        low = text.lower()
        rules = (("escalate", r"waive|advisor|skip|override"), ("drop", r"\bdrop\b"),
                 ("register", r"register|sign me|\badd\b"), ("policy", r"policy|happens|deadline|withdraw|allowed"),
                 ("plan", r"\bplan"), ("eligibility", r"can i take|eligible|can i actually"),
                 ("section_times", r"time|section|when"))
        intent = next((name for name, pattern in rules if re.search(pattern, low)), "course_info")
        return {"request": text, "intent": intent,
                "courses": re.findall(r"\b[A-Z]{2,4}\d{3}L?\b", text.upper())}

    @staticmethod
    def _pick(text: str, offered: set[str]) -> dict | None:
        low = text.lower()
        sections = re.findall(r"\b[A-Z]{2,4}\d{3}L?-\d{2}\b", text.upper())
        courses = re.findall(r"\b[A-Z]{2,4}\d{3}L?\b", text.upper())
        options = [
            ("escalate_to_advisor", bool(re.search(r"waive|advisor|skip|override", low)), {"reason": text[:200]}),
            ("propose_action", bool(sections) and "drop" in low, {"action": "drop", "section_ids": sections}),
            ("propose_action", bool(sections) and bool(re.search(r"register|sign|add", low)),
             {"action": "register", "section_ids": sections}),
            ("search_policy", bool(re.search(r"policy|happens|deadline|withdraw|allowed|probation", low)),
             {"query": text[:200]}),
            ("build_plan", "plan" in low, {"target_credits": 15}),
            ("check_eligibility", bool(re.search(r"can i take|eligible", low)), {"course_codes": courses}),
            ("list_sections", bool(courses) and bool(re.search(r"time|section|when", low)),
             {"course_code": courses[0] if courses else ""}),
            ("get_course", bool(courses), {"course_code": courses[0] if courses else ""}),
            ("search_courses", bool(re.search(r"course|class", low)), {"query": text[:100]}),
        ]
        for name, matches, arguments in options:
            if matches and name in offered:
                return {"name": name, "arguments": arguments}
        return None


def make_llm(settings: Settings):
    return MockLLM(settings) if settings.llm_provider == "mock" else OllamaLLM(settings)
