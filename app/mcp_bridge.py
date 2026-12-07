from __future__ import annotations

import logging
import os
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult

from app.config import Settings

logger = logging.getLogger("mcppg")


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

    async def stop(self) -> None:
        if self._stack:
            await self._stack.aclose()
        self._stack = None
        self.session = None
        self.connection_id = None

    async def call(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if not self.session:
            raise RuntimeError("MCP not started")
        return _result(await self.session.call_tool(tool, arguments or {}))

    async def call_db(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if not self.connection_id:
            raise RuntimeError("Not connected")
        payload = {"connectionId": self.connection_id, **(arguments or {})}
        return await self.call(tool, payload)

    async def list_tools(self) -> list[Any]:
        if not self.session:
            raise RuntimeError("MCP not started")
        result = await self.session.list_tools()
        return list(result.tools)
