"""MCP server exposing the read-only catalog and policy tools over stdio.

Run alone:  python -m mcp_server.server
"""
import logging
import sys

from mcp.server.mcpserver import MCPServer

from app import catalog
from app.config import Settings
from app.db import Store
from app.retrieval import PolicyIndex

logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
settings = Settings()
store = Store(settings.db_path)
store.seed(settings.seed_dir)
index = PolicyIndex(settings.policy_dir, settings.retrieval, settings.guards)
mcp = MCPServer("smartenroll-catalog", log_level="WARNING")


@mcp.tool()
def search_courses(query: str) -> dict:
    """Search the course catalog by topic, title or keyword."""
    return catalog.search_courses(store, query)


@mcp.tool()
def get_course(course_code: str) -> dict:
    """Get one course: description, credits, prerequisites and sections."""
    return catalog.get_course(store, course_code)


@mcp.tool()
def list_sections(course_code: str) -> dict:
    """List next term's sections of a course with meeting times and free seats."""
    return catalog.list_sections(store, course_code)


@mcp.tool()
def search_policy(query: str) -> dict:
    """Search university policy. Returns matching sections with their ids."""
    return catalog.search_policy(index, query)


if __name__ == "__main__":
    mcp.run()
