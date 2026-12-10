"""LLM agent that uses @microsoft/postgres-mcp tools (parallel tool calls)."""

from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from typing import Any

from openai import AsyncOpenAI

from app.config import Settings
from app.mcp_bridge import PostgresMCP

_HIDDEN = {
    "postgres_mcp_connect",
    "postgres_mcp_disconnect",
    "postgres_mcp_add_connection",
    "postgres_mcp_remove_connection",
    "postgres_mcp_list_connection_profiles",
    "postgres_mcp_list_databases",
    "postgres_mcp_modify",
    "postgres_mcp_bulk_load_csv",
    "postgres_mcp_describe_csv",
    "postgres_mcp_get_server_capabilities",
    "postgres_mcp_get_metrics_group",
}

_SYSTEM = """You are a read-only data assistant with PostgreSQL MCP tools.
A database connection is already open to ONE user database — never ask for connection strings.
When a tool needs connectionId it is injected automatically.
You can only read data (SELECT). Never attempt INSERT/UPDATE/DELETE/DDL.

Scope rules (mandatory):
- Stay inside the already connected database only. Do not list, mention, or switch to other databases (including the default `postgres` DB).
- About users/roles: only the connected role. You may answer with current_user / session_user for this connection (e.g. SELECT current_user). Never list, enumerate, or describe other Postgres roles/users (no pg_roles dumps, no "all users").
- Work ONLY with schemas/tables owned by current_user (the DB role from the connection).
- NEVER explore pg_catalog, information_schema, pg_toast, or any pg_* system schema as data sources (except the tiny ownership/current_user helpers below).
- First discover owned objects with postgres_mcp_query, for example:
  SELECT n.nspname AS schema, c.relname AS table_name
  FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE c.relkind IN ('r','p','v','m')
    AND n.nspname NOT IN ('pg_catalog','information_schema','pg_toast')
    AND n.nspname NOT LIKE 'pg\\_%'
    AND c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
  ORDER BY 1, 2;
- postgres_mcp_db_context MUST always pass schemaName of an owned user schema.
- Load table/column comments (obj_description / col_description) only for those objects.
- You may call multiple tools in parallel in one step.
Then run postgres_mcp_query and answer in the user's language.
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

    try:
        payload = await mcp.call_db(name, args)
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
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": _SYSTEM},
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
            return {"answer": choice.content or "", "trace": trace}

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

        results = await asyncio.gather(*[_run_one_tool(mcp, tc) for tc in tool_calls])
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

    return {"answer": "Stopped: too many tool rounds.", "trace": trace}
