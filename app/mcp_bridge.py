"""stdio client to @microsoft/postgres-mcp."""

from __future__ import annotations

import logging
import os
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult

from app.config import Settings

logger = logging.getLogger("mcppg.mcp")


def _result(result: CallToolResult) -> Any:
    if result.isError:
        texts = [getattr(b, "text", "") for b in result.content if getattr(b, "text", None)]
        raise RuntimeError("; ".join(texts) or "MCP tool error")
    if result.structuredContent is not None:
        return result.structuredContent
    texts = [b.text for b in result.content if getattr(b, "text", None)]
    return texts[0] if len(texts) == 1 else texts


class PostgresMCP:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._stack: AsyncExitStack | None = None
        self.session: ClientSession | None = None
        self.profile_id: str | None = None
        self.connection_id: str | None = None

    async def start(self) -> None:
        env = {**os.environ}
        env["POSTGRES_MCP_CONNECTION_STRING"] = self.settings.connection_string
        env["POSTGRES_MCP_PROFILE_NAME"] = self.settings.profile_name

        params = StdioServerParameters(
            command=self.settings.npx_path,
            args=["-y", "@microsoft/postgres-mcp", "run"],
            env=env,
        )
        self._stack = AsyncExitStack()
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()
        await self._connect()
        logger.info("MCP connected connection_id=%s", self.connection_id)

    async def _connect(self) -> None:
        assert self.session is not None
        profiles = await self.call("postgres_mcp_list_connection_profiles", {})
        items = (profiles or {}).get("profiles") if isinstance(profiles, dict) else None
        if not items:
            raise RuntimeError(f"No MCP profiles: {profiles!r}")

        wanted = self.settings.profile_name
        profile_id = None
        for item in items:
            name = str(item.get("profileName") or "")
            pid = item.get("profileId")
            if pid and (name == wanted or name.startswith(f"{wanted} ")):
                profile_id = str(pid)
                break
        if not profile_id:
            profile_id = str(items[0].get("profileId") or "")
        if not profile_id:
            raise RuntimeError(f"No profileId in: {profiles!r}")

        self.profile_id = profile_id
        connected = await self.call("postgres_mcp_connect", {"profileId": profile_id})
        if not isinstance(connected, dict) or connected.get("success") is False:
            raise RuntimeError(
                (connected or {}).get("message") if isinstance(connected, dict) else connected
            )
        connection_id = connected.get("connectionId")
        if not connection_id:
            raise RuntimeError(f"No connectionId: {connected!r}")
        self.connection_id = str(connection_id)

    async def stop(self) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self._stack = None
        self.session = None
        self.connection_id = None
        self.profile_id = None

    async def call(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if self.session is None:
            raise RuntimeError("MCP not started")
        return _result(await self.session.call_tool(tool, arguments or {}))

    async def call_db(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if not self.connection_id:
            raise RuntimeError("Not connected")
        payload = dict(arguments or {})
        payload.setdefault("connectionId", self.connection_id)
        return await self.call(tool, payload)
