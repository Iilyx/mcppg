"""Persistent stdio client to @microsoft/postgres-mcp."""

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


def _tool_result_to_json(result: CallToolResult) -> Any:
    if result.isError:
        texts = []
        for block in result.content:
            text = getattr(block, "text", None)
            if text:
                texts.append(text)
        raise RuntimeError("; ".join(texts) or "MCP tool error")

    if result.structuredContent is not None:
        return result.structuredContent

    texts: list[str] = []
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            texts.append(text)
    if len(texts) == 1:
        return texts[0]
    return texts


class PostgresMCP:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._stack: AsyncExitStack | None = None
        self.session: ClientSession | None = None
        self.profile_id: str | None = None
        self.connection_id: str | None = None

    def _server_env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if v is not None}
        if self.settings.node_path_extra:
            env["PATH"] = f"{self.settings.node_path_extra}:{env.get('PATH', '')}"
        env["POSTGRES_MCP_CONNECTION_STRING"] = self.settings.connection_string
        env["POSTGRES_MCP_PROFILE_NAME"] = self.settings.profile_name
        return env

    async def start(self) -> None:
        params = StdioServerParameters(
            command=self.settings.npx_path,
            args=["-y", "@microsoft/postgres-mcp", "run"],
            env=self._server_env(),
        )
        self._stack = AsyncExitStack()
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()
        await self._connect_default()
        logger.info(
            "MCP ready profile_id=%s connection_id=%s",
            self.profile_id,
            self.connection_id,
        )

    async def _connect_default(self) -> None:
        assert self.session is not None
        profiles = await self.call("postgres_mcp_list_connection_profiles", {})
        if not isinstance(profiles, dict):
            raise RuntimeError(f"Unexpected profiles payload: {profiles!r}")

        items = profiles.get("profiles") or []
        if not isinstance(items, list) or not items:
            raise RuntimeError(f"No MCP profiles available: {profiles!r}")

        wanted = self.settings.profile_name
        profile_id = None
        for item in items:
            if not isinstance(item, dict):
                continue
            name = str(item.get("profileName") or item.get("name") or "")
            pid = item.get("profileId") or item.get("id")
            if not pid:
                continue
            # env profile is exposed as "<name> (env)"
            if name == wanted or name.startswith(f"{wanted} ") or name.endswith("(env)"):
                profile_id = str(pid)
                if name == wanted or name.startswith(f"{wanted} "):
                    break

        if profile_id is None:
            first = items[0]
            profile_id = str(first.get("profileId") or first.get("id") or "") or None

        if not profile_id:
            raise RuntimeError(f"No MCP profile found in: {profiles!r}")

        self.profile_id = profile_id
        connected = await self.call(
            "postgres_mcp_connect",
            {"profileId": profile_id},
        )
        if not isinstance(connected, dict):
            raise RuntimeError(f"Unexpected connect payload: {connected!r}")
        if connected.get("success") is False:
            raise RuntimeError(connected.get("message") or str(connected))
        connection_id = (
            connected.get("connectionId")
            or connected.get("id")
            or connected.get("connection_id")
        )
        if not connection_id:
            raise RuntimeError(f"Connect did not return connectionId: {connected!r}")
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
            raise RuntimeError("MCP session is not started")
        result = await self.session.call_tool(tool, arguments or {})
        return _tool_result_to_json(result)

    async def call_with_connection(
        self, tool: str, arguments: dict[str, Any] | None = None
    ) -> Any:
        if not self.connection_id:
            raise RuntimeError("Not connected")
        payload = dict(arguments or {})
        payload.setdefault("connectionId", self.connection_id)
        return await self.call(tool, payload)

    async def list_tools(self) -> list[dict[str, Any]]:
        if self.session is None:
            raise RuntimeError("MCP session is not started")
        tools = await self.session.list_tools()
        return [
            {
                "name": t.name,
                "description": t.description,
                "inputSchema": t.inputSchema,
            }
            for t in tools.tools
        ]
