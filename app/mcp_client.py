"""Synchronous bridge to the catalog MCP server (started as a stdio subprocess)."""
import asyncio
import json
import os
import sys
import threading

from mcp import Client, StdioServerParameters

from app.config import ROOT, Settings


class CatalogClient:
    def __init__(self, settings: Settings, timeout: float = 30.0):
        self.settings, self.timeout = settings, timeout
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.queue: asyncio.Queue | None = None
        self.ready = threading.Event()
        self.error: BaseException | None = None
        self.task = None
        self.lock = threading.Lock()

    def _parameters(self) -> StdioServerParameters:
        s = self.settings
        env = {**os.environ, "DB_PATH": s.db_path, "SEED_DIR": s.seed_dir, "POLICY_DIR": s.policy_dir,
               "RETRIEVAL": s.retrieval, "GUARDS": "1" if s.guards else "0", "APP_ENV": s.environment}
        return StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"], env=env,
                                     cwd=str(ROOT))

    async def _serve(self) -> None:
        """One task owns the connection, as the MCP library requires."""
        self.queue = asyncio.Queue()
        try:
            async with Client(self._parameters()) as client:
                self.ready.set()
                while True:
                    item = await self.queue.get()
                    if item is None:
                        return
                    name, arguments, future = item
                    try:
                        future.set_result(await client.call_tool(name, arguments))
                    except Exception as exc:  # reported to the caller as a tool error
                        future.set_exception(exc)
        except BaseException as exc:
            self.error = exc
        finally:
            self.ready.set()

    def _start(self) -> None:
        with self.lock:
            if self.task and not self.task.done():
                return
            self.ready.clear()
            self.error = None
            self.task = asyncio.run_coroutine_threadsafe(self._serve(), self.loop)
        if not self.ready.wait(self.timeout) or self.error:
            raise ConnectionError(f"MCP server did not start: {self.error}")

    def call(self, name: str, arguments: dict) -> dict:
        self._start()

        async def request():
            future = self.loop.create_future()
            await self.queue.put((name, arguments, future))
            return await future

        result = asyncio.run_coroutine_threadsafe(request(), self.loop).result(self.timeout)
        text = "".join(getattr(c, "text", "") for c in result.content)
        if result.is_error:
            raise ConnectionError(f"MCP tool {name} failed: {text[:200]}")
        data = result.structured_content
        if not isinstance(data, dict):
            data = json.loads(text)
        return data.get("result", data) if set(data) == {"result"} else data

    def close(self) -> None:
        if self.task and not self.task.done() and self.queue is not None:
            self.loop.call_soon_threadsafe(self.queue.put_nowait, None)
            try:
                self.task.result(10)
            except Exception:
                pass
        self.loop.call_soon_threadsafe(self.loop.stop)
