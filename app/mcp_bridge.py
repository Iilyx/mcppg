from __future__ import annotations

import asyncio
import logging
import os
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult

from app.config import Settings

logger = logging.getLogger("mcppg")

_SYSTEM_SCHEMAS = frozenset(
    {"pg_catalog", "information_schema", "pg_toast", "pg_temp_1", "pg_toast_temp_1"}
)


def _result(result: CallToolResult) -> Any:
    if result.isError:
        texts = [getattr(b, "text", "") for b in result.content if getattr(b, "text", None)]
        raise RuntimeError("; ".join(t for t in texts if t) or "MCP error")
    if result.structuredContent is not None:
        return result.structuredContent
    texts = [b.text for b in result.content if getattr(b, "text", None)]
    return texts[0] if len(texts) == 1 else texts


@dataclass
class _Worker:
    stack: AsyncExitStack
    session: ClientSession
    connection_id: str
    lock: asyncio.Lock


class PostgresMCP:
    """Pool of MCP stdio sessions so tool calls can run in parallel."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.connection_id: str | None = None
        self._workers: list[_Worker] = []
        self._pool: asyncio.Queue[_Worker] | None = None
        self._tools_cache: list[Any] | None = None

    def _server_env(self) -> dict[str, str]:
        return {
            **os.environ,
            "POSTGRES_MCP_CONNECTION_STRING": self.settings.connection_string,
            "POSTGRES_MCP_PROFILE_NAME": self.settings.profile_name,
        }

    async def _open_worker(self) -> _Worker:
        params = StdioServerParameters(
            command=self.settings.npx_path,
            args=["-y", "@microsoft/postgres-mcp", "run"],
            env=self._server_env(),
        )
        stack = AsyncExitStack()
        read, write = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()

        profiles_raw = await session.call_tool(
            "postgres_mcp_list_connection_profiles", {}
        )
        profiles = _result(profiles_raw)
        items = profiles.get("profiles") if isinstance(profiles, dict) else None
        if not items:
            await stack.aclose()
            raise RuntimeError(f"No profiles: {profiles!r}")

        wanted = self.settings.profile_name
        profile_id = next(
            (
                str(i["profileId"])
                for i in items
                if i.get("profileId")
                and str(i.get("profileName", "")).startswith(wanted)
            ),
            str(items[0].get("profileId") or ""),
        )
        if not profile_id:
            await stack.aclose()
            raise RuntimeError(f"No profileId: {profiles!r}")

        connected = _result(
            await session.call_tool(
                "postgres_mcp_connect", {"profileId": profile_id}
            )
        )
        if not isinstance(connected, dict) or connected.get("success") is False:
            await stack.aclose()
            msg = connected.get("message") if isinstance(connected, dict) else connected
            raise RuntimeError(msg)
        connection_id = str(connected.get("connectionId") or "")
        if not connection_id:
            await stack.aclose()
            raise RuntimeError(f"No connectionId: {connected!r}")

        return _Worker(
            stack=stack,
            session=session,
            connection_id=connection_id,
            lock=asyncio.Lock(),
        )

    async def start(self) -> None:
        size = self.settings.mcp_pool_size
        self._pool = asyncio.Queue()
        for i in range(size):
            worker = await self._open_worker()
            self._workers.append(worker)
            await self._pool.put(worker)
            logger.info("mcp worker %s/%s ready %s", i + 1, size, worker.connection_id)
        self.connection_id = self._workers[0].connection_id
        self._tools_cache = await self.list_tools(force=True)

    async def stop(self) -> None:
        for worker in self._workers:
            await worker.stack.aclose()
        self._workers.clear()
        self._pool = None
        self.connection_id = None
        self._tools_cache = None

    def _guard_args(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Block system-schema exploration via db_context."""
        args = dict(arguments)
        if tool != "postgres_mcp_db_context":
            return args

        schema = str(args.get("schemaName") or args.get("schema") or "").strip()
        if not schema:
            raise RuntimeError(
                "postgres_mcp_db_context requires schemaName "
                "(user schema owned by current_user; not pg_catalog/information_schema)."
            )
        if schema in _SYSTEM_SCHEMAS or schema.startswith("pg_"):
            raise RuntimeError(
                f"System schema '{schema}' is blocked; use schemas owned by current_user."
            )
        return args

    async def call(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if self._pool is None:
            raise RuntimeError("MCP not started")
        worker = await self._pool.get()
        try:
            async with worker.lock:
                return _result(
                    await worker.session.call_tool(tool, arguments or {})
                )
        finally:
            await self._pool.put(worker)

    async def call_db(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if not self.connection_id:
            raise RuntimeError("Not connected")
        if self._pool is None:
            raise RuntimeError("MCP not started")
        guarded = self._guard_args(tool, arguments or {})
        worker = await self._pool.get()
        try:
            payload = {
                "connectionId": worker.connection_id,
                **guarded,
            }
            async with worker.lock:
                return _result(await worker.session.call_tool(tool, payload))
        finally:
            await self._pool.put(worker)

    async def list_tools(self, force: bool = False) -> list[Any]:
        if not force and self._tools_cache is not None:
            return self._tools_cache
        if not self._workers:
            raise RuntimeError("MCP not started")
        worker = self._workers[0]
        async with worker.lock:
            result = await worker.session.list_tools()
        self._tools_cache = list(result.tools)
        return self._tools_cache
