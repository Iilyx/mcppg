from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult

from app.config import Settings

logger = logging.getLogger("mcppg")

_COMMENTS_SQL = """
SELECT
  n.nspname AS schema,
  c.relname AS table,
  obj_description(c.oid) AS table_comment,
  a.attname AS column,
  col_description(a.attrelid, a.attnum) AS column_comment
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid
WHERE c.relkind = 'r'
  AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
  AND a.attnum > 0
  AND NOT a.attisdropped
ORDER BY 1, 2, a.attnum
LIMIT 5000
""".strip()


def _result(result: CallToolResult) -> Any:
    if result.isError:
        texts = [getattr(b, "text", "") for b in result.content if getattr(b, "text", None)]
        raise RuntimeError("; ".join(t for t in texts if t) or "MCP error")
    if result.structuredContent is not None:
        return result.structuredContent
    texts = [b.text for b in result.content if getattr(b, "text", None)]
    return texts[0] if len(texts) == 1 else texts


class PostgresMCP:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._stack: AsyncExitStack | None = None
        self.session: ClientSession | None = None
        self.connection_id: str | None = None
        self._call_lock = asyncio.Lock()
        self.schema_cache: str | None = None
        self._tools_cache: list[Any] | None = None

    async def start(self) -> None:
        env = {
            **os.environ,
            "POSTGRES_MCP_CONNECTION_STRING": self.settings.connection_string,
            "POSTGRES_MCP_PROFILE_NAME": self.settings.profile_name,
        }
        params = StdioServerParameters(
            command=self.settings.npx_path,
            args=["-y", "@microsoft/postgres-mcp", "run"],
            env=env,
        )
        self._stack = AsyncExitStack()
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()

        profiles = await self.call("postgres_mcp_list_connection_profiles", {})
        items = profiles.get("profiles") if isinstance(profiles, dict) else None
        if not items:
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
            raise RuntimeError(f"No profileId: {profiles!r}")

        connected = await self.call("postgres_mcp_connect", {"profileId": profile_id})
        if not isinstance(connected, dict) or connected.get("success") is False:
            msg = connected.get("message") if isinstance(connected, dict) else connected
            raise RuntimeError(msg)
        self.connection_id = str(connected.get("connectionId") or "")
        if not self.connection_id:
            raise RuntimeError(f"No connectionId: {connected!r}")
        logger.info("connected %s", self.connection_id)

        await self.warm_cache()

    async def warm_cache(self) -> None:
        """Prefetch schema + comments once so /ask skips those tool rounds."""
        context = await self.call_db(
            "postgres_mcp_db_context", {"objectType": "tables"}
        )
        comments = await self.call_db(
            "postgres_mcp_query",
            {"query": _COMMENTS_SQL, "maxResultRows": 5000},
        )
        payload = json.dumps(
            {"tables_context": context, "comments": comments},
            ensure_ascii=False,
            default=str,
        )
        limit = self.settings.schema_cache_max_chars
        if len(payload) > limit:
            payload = payload[:limit] + "\n...[schema cache truncated]"
        self.schema_cache = payload
        self._tools_cache = await self.list_tools(force=True)
        logger.info("schema cache ready (%s chars)", len(payload))

    async def stop(self) -> None:
        if self._stack:
            await self._stack.aclose()
        self._stack = None
        self.session = None
        self.connection_id = None
        self.schema_cache = None
        self._tools_cache = None

    async def call(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if not self.session:
            raise RuntimeError("MCP not started")
        # stdio MCP: serialize requests to avoid response races
        async with self._call_lock:
            return _result(await self.session.call_tool(tool, arguments or {}))

    async def call_db(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if not self.connection_id:
            raise RuntimeError("Not connected")
        payload = {"connectionId": self.connection_id, **(arguments or {})}
        return await self.call(tool, payload)

    async def list_tools(self, force: bool = False) -> list[Any]:
        if not force and self._tools_cache is not None:
            return self._tools_cache
        if not self.session:
            raise RuntimeError("MCP not started")
        result = await self.session.list_tools()
        self._tools_cache = list(result.tools)
        return self._tools_cache
