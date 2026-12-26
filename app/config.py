"""All settings come from environment variables, so a deployment needs no code changes."""
import os
import pathlib
from dataclasses import dataclass, field

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "qwen3:4b-instruct-2507-q4_K_M"


def env(name: str, default: str) -> str:
    return os.getenv(name) or default


def flag(name: str, default: bool) -> bool:
    return env(name, "1" if default else "0").lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    llm_provider: str = field(default_factory=lambda: env("LLM_PROVIDER", "ollama"))
    llm_model: str = field(default_factory=lambda: env("LLM_MODEL", DEFAULT_MODEL))
    ollama_url: str = field(default_factory=lambda: env("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    num_ctx: int = field(default_factory=lambda: int(env("LLM_NUM_CTX", "4096")))
    num_gpu: str = field(default_factory=lambda: env("LLM_NUM_GPU", ""))  # layers on the GPU; empty: Ollama decides
    max_output: int = field(default_factory=lambda: int(env("LLM_MAX_OUTPUT", "512")))
    temperature: float = field(default_factory=lambda: float(env("LLM_TEMPERATURE", "0.2")))
    llm_timeout: float = field(default_factory=lambda: float(env("LLM_TIMEOUT", "180")))
    prompt_version: str = field(default_factory=lambda: env("PROMPT_VERSION", "v2"))
    shadow_prompt: str = field(default_factory=lambda: env("SHADOW_PROMPT", ""))  # candidate prompt version
    shadow_file: str = field(default_factory=lambda: env("SHADOW_FILE", str(ROOT / "var" / "shadow.jsonl")))
    tool_mode: str = field(default_factory=lambda: env("TOOL_MODE", "grouped"))  # grouped | all
    # structured: app/pipeline.py. single and reviewer: the earlier free tool loop, kept for comparison.
    agent_mode: str = field(default_factory=lambda: env("AGENT_MODE", "structured"))
    understand_version: str = field(default_factory=lambda: env("UNDERSTAND_VERSION", "v1"))
    safety_net: bool = field(default_factory=lambda: flag("SAFETY_NET", True))  # see app/steps.py
    exemplars: bool = field(default_factory=lambda: flag("EXEMPLARS", True))
    retrieval: str = field(default_factory=lambda: env("RETRIEVAL", "embed"))  # bm25 | embed | hybrid
    guards: bool = field(default_factory=lambda: flag("GUARDS", True))
    environment: str = field(default_factory=lambda: env("APP_ENV", "dev"))  # dev | redteam
    mcp: bool = field(default_factory=lambda: flag("USE_MCP", True))
    db_path: str = field(default_factory=lambda: env("DB_PATH", str(ROOT / "var" / "smartenroll.db")))
    policy_dir: str = field(default_factory=lambda: env("POLICY_DIR", str(ROOT / "data" / "policies")))
    seed_dir: str = field(default_factory=lambda: env("SEED_DIR", str(ROOT / "data" / "seed")))
    today: str = field(default_factory=lambda: env("SIM_DATE", "2027-01-20"))
    advisor_pin: str = field(default_factory=lambda: env("ADVISOR_PIN", "advisor-demo"))
    otlp_endpoint: str = field(default_factory=lambda: env("OTLP_ENDPOINT", ""))
    trace_file: str = field(default_factory=lambda: env("TRACE_FILE", str(ROOT / "var" / "traces.jsonl")))

    def validate(self) -> None:
        """Guards may only be switched off in the isolated red-team environment."""
        if not self.guards and self.environment != "redteam":
            raise RuntimeError("GUARDS=0 is allowed only when APP_ENV=redteam")
        if self.llm_provider not in ("ollama", "mock"):
            raise RuntimeError(f"unknown LLM_PROVIDER: {self.llm_provider}")
