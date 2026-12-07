"""LLM agent that uses @microsoft/postgres-mcp tools."""

from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from typing import Any

from openai import AsyncOpenAI

from app.config import Settings
from app.mcp_bridge import PostgresMCP

# tools that would break the shared session / slow / write — hide from the LLM
_HIDDEN = {
    "postgres_mcp_connect",
    "postgres_mcp_disconnect",
    "postgres_mcp_add_connection",
    "postgres_mcp_remove_connection",
    "postgres_mcp_list_connection_profiles",
    "postgres_mcp_modify",
    "postgres_mcp_bulk_load_csv",
    "postgres_mcp_describe_csv",
    "postgres_mcp_get_server_capabilities",
    "postgres_mcp_get_metrics_group",
}

_SYSTEM = """You are a read-only data assistant with PostgreSQL MCP tools.
A database connection is already open — never ask for connection strings.
When a tool needs connectionId it is injected automatically.
You can only read data (SELECT). Never attempt INSERT/UPDATE/DELETE/DDL.

Cached schema + table/column comments are already provided below.
Do NOT re-fetch schema or comments unless the cache is clearly insufficient.
Prefer a single postgres_mcp_query to answer.
Answer the user in their language using the tool results.

## Cached schema and comments
{schema_cache}
"""


def _openai_tools(mcp_tools: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for tool in mcp_tools:
        if tool.name in _HIDDEN:
            continue
        schema = deepcopy(tool.inputSchema or {"type": "object", "properties": {}})
        props = schema.get("properties") or {}
        if "connectionId" in props:
            props.pop("connectionId", None)
            required = schema.get("required") or []
            schema["required"] = [r for r in required if r != "connectionId"]
        out.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or tool.name,
                    "parameters": schema,
                },
            }
        )
    return out


async def _run_one_tool(
    mcp: PostgresMCP, tc: Any
) -> tuple[Any, str, dict[str, Any], Any, str | None]:
    name = tc.function.name
    try:
        args = json.loads(tc.function.arguments or "{}")
    except json.JSONDecodeError:
        args = {}
    if not isinstance(args, dict):
        args = {}
    if mcp.connection_id:
        args.setdefault("connectionId", mcp.connection_id)

    try:
        payload = await mcp.call(name, args)
        err = None
    except Exception as exc:  # noqa: BLE001
        payload = None
        err = str(exc)
    return tc, name, args, payload, err


async def ask(settings: Settings, mcp: PostgresMCP, message: str) -> dict[str, Any]:
    if not settings.vision_api_key:
        raise RuntimeError("VISION_API_KEY is required for /ask")
    client_kwargs: dict[str, Any] = {"api_key": settings.vision_api_key}
    if settings.vision_api_base_url:
        client_kwargs["base_url"] = settings.vision_api_base_url
    client = AsyncOpenAI(**client_kwargs)

    tools = _openai_tools(await mcp.list_tools())
    schema_cache = mcp.schema_cache or "(schema cache empty)"
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": _SYSTEM.format(schema_cache=schema_cache)},
        {"role": "user", "content": message},
    ]
    trace: list[dict[str, Any]] = []

    for _ in range(settings.agent_max_rounds):
        response = await client.chat.completions.create(
            model=settings.vision_model,
            messages=messages,
            tools=tools or None,
            tool_choice="auto" if tools else None,
        )
        choice = response.choices[0].message
        tool_calls = choice.tool_calls or []

        if not tool_calls:
            answer = choice.content or ""
            return {"answer": answer, "trace": trace}

        messages.append(
            {
                "role": "assistant",
                "content": choice.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ],
            }
        )

        # Launch together; MCP calls are serialized by an internal lock on stdio.
        results = await asyncio.gather(
            *[_run_one_tool(mcp, tc) for tc in tool_calls]
        )
        for tc, name, args, payload, err in results:
            trace.append(
                {"tool": name, "arguments": args, "result": payload, "error": err}
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(
                        {"result": payload, "error": err},
                        ensure_ascii=False,
                        default=str,
                    ),
                }
            )

    return {
        "answer": "Stopped: too many tool rounds.",
        "trace": trace,
    }
