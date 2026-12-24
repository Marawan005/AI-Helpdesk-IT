"""Builds the agent and its parts from settings. Used by the API, the eval runner and tests."""
import os

from app.agent import Agent
from app.config import Settings
from app.db import Store
from app.llm import make_llm
from app.mcp_client import CatalogClient
from app.retrieval import PolicyIndex
from app.telemetry import Telemetry
from app.tools import Faults, Gateway


def build(settings: Settings, store: Store | None = None) -> Agent:
    settings.validate()
    if store is None:
        store = Store(settings.db_path)
    store.seed(settings.seed_dir)
    names = tuple(store.student(r["id"])["name"] for r in store.execute("SELECT id FROM students"))
    telemetry = Telemetry(settings.trace_file, settings.otlp_endpoint, names)
    client = index = None
    if settings.mcp:
        if settings.db_path == ":memory:":
            raise ValueError("the MCP server needs a database file")
        client = CatalogClient(settings)
    else:
        index = PolicyIndex(settings.policy_dir, settings.retrieval, settings.guards)
    gateway = Gateway(Faults(os.getenv("FAULTS", "")))
    return Agent(store, settings, make_llm(settings), gateway, telemetry, client, index)
