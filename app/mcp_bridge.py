from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult

from app.config import Settings

logger = logging.getLogger("mcppg")

_SYSTEM_SCHEMAS = frozenset(
    {"pg_catalog", "information_schema", "pg_toast", "pg_temp_1", "pg_toast_temp_1"}
)

# Only objects owned by the connected role (not system catalogs, not other owners).
_SCOPE_SQL = """
SELECT
  current_user AS db_user,
  n.nspname AS schema_name,
  c.relname AS table_name,
  c.relkind AS relkind,
  pg_catalog.pg_get_userbyid(c.relowner) AS owner
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p', 'v', 'm')
  AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
  AND n.nspname NOT LIKE 'pg\\_%'
  AND c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
ORDER BY 2, 3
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


def _rows_from_query_payload(payload: Any) -> list[dict[str, Any]]:
    if payload is None:
        return []
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("rows", "data", "result", "results"):
        value = payload.get(key)
        if isinstance(value, list) and value and isinstance(value[0], dict):
            return value
    for key in ("result", "data", "content"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            found = _rows_from_query_payload(nested)
            if found:
                return found
        if isinstance(nested, list) and nested and isinstance(nested[0], dict):
            return nested
    return []


def _format_scope(payload: Any, limit: int) -> tuple[str, set[str], str | None]:
    rows = _rows_from_query_payload(payload)
    if not rows:
        raw = json.dumps(payload, ensure_ascii=False, default=str)
        text = raw[:limit] + ("\n...[truncated]" if len(raw) > limit else "")
        return text, set(), None

    db_user = str(rows[0].get("db_user") or "") or None
    by_schema: dict[str, list[str]] = {}
    for row in rows:
        schema = str(row.get("schema_name") or row.get("schema") or "").strip()
        table = str(row.get("table_name") or row.get("table") or "").strip()
        if not schema or not table:
            continue
        if schema in _SYSTEM_SCHEMAS or schema.startswith("pg_"):
            continue
        by_schema.setdefault(schema, []).append(table)

    lines = [f"db_user={db_user}" if db_user else "db_user=?", "allowed objects:"]
    for schema in sorted(by_schema):
        lines.append(f"{schema}:")
        for table in by_schema[schema]:
            lines.append(f"  - {table}")
    text = "\n".join(lines)
    if len(text) > limit:
        text = text[:limit] + "\n...[scope truncated]"
    return text, set(by_schema), db_user


@dataclass
class _Worker:
    stack: AsyncExitStack
    session: ClientSession
    connection_id: str
    lock: asyncio.Lock


@dataclass
class PostgresMCP:
    """Pool of MCP stdio sessions so tool calls can run in parallel."""

    settings: Settings
    connection_id: str | None = None
    scope_text: str | None = None
    db_user: str | None = None
    allowed_schemas: set[str] = field(default_factory=set)
    _workers: list[_Worker] = field(default_factory=list)
    _pool: asyncio.Queue[_Worker] | None = None
    _tools_cache: list[Any] | None = None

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
        await self.warm_scope()

    async def warm_scope(self) -> None:
        payload = await self.call_db(
            "postgres_mcp_query",
            {"query": _SCOPE_SQL, "maxResultRows": 5000},
        )
        text, schemas, db_user = _format_scope(
            payload, self.settings.scope_max_chars
        )
        self.scope_text = text
        self.allowed_schemas = schemas
        self.db_user = db_user
        logger.info(
            "scope ready user=%s schemas=%s chars=%s",
            db_user,
            sorted(schemas),
            len(text),
        )

    async def stop(self) -> None:
        for worker in self._workers:
            await worker.stack.aclose()
        self._workers.clear()
        self._pool = None
        self.connection_id = None
        self.scope_text = None
        self.db_user = None
        self.allowed_schemas = set()
        self._tools_cache = None

    def _guard_args(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Block system-schema exploration; force db_context into allowed schemas."""
        args = dict(arguments)
        if tool != "postgres_mcp_db_context":
            return args

        schema = str(args.get("schemaName") or args.get("schema") or "").strip()
        if schema and (schema in _SYSTEM_SCHEMAS or schema.startswith("pg_")):
            raise RuntimeError(
                f"System schema '{schema}' is blocked; use allowed user schemas only."
            )
        if self.allowed_schemas:
            if schema and schema not in self.allowed_schemas:
                raise RuntimeError(
                    f"Schema '{schema}' is outside the connected role scope. "
                    f"Allowed: {sorted(self.allowed_schemas)}"
                )
            if not schema:
                # pick a single schema if only one; otherwise require explicit name
                if len(self.allowed_schemas) == 1:
                    only = next(iter(self.allowed_schemas))
                    args["schemaName"] = only
                else:
                    raise RuntimeError(
                        "postgres_mcp_db_context requires schemaName from allowed "
                        f"schemas: {sorted(self.allowed_schemas)}"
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
