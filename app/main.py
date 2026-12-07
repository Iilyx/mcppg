from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.mcp_bridge import PostgresMCP

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("mcppg")

mcp: PostgresMCP | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global mcp
    settings = get_settings()
    bridge = PostgresMCP(settings)
    await bridge.start()
    mcp = bridge
    try:
        yield
    finally:
        await bridge.stop()
        mcp = None


app = FastAPI(
    title="mcppg",
    description="HTTP API that calls @microsoft/postgres-mcp tools (no direct SQL driver)",
    version="0.4.0",
    lifespan=lifespan,
)


def _bridge() -> PostgresMCP:
    if mcp is None:
        raise HTTPException(status_code=503, detail="MCP not ready")
    return mcp


class QueryBody(BaseModel):
    query: str = Field(..., min_length=1)
    maxResultRows: int | None = Field(default=None, ge=1)


class ModifyBody(BaseModel):
    statement: str = Field(..., min_length=1)


class ToolCallBody(BaseModel):
    tool: str = Field(..., min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)
    inject_connection_id: bool = True


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "service": "mcppg",
        "mcp": "@microsoft/postgres-mcp",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
async def health() -> dict[str, Any]:
    bridge = _bridge()
    return {
        "status": "ok",
        "profile_id": bridge.profile_id,
        "connection_id": bridge.connection_id,
    }


@app.get("/tools")
async def tools() -> dict[str, Any]:
    return {"tools": await _bridge().list_tools()}


@app.get("/databases")
async def databases() -> Any:
    try:
        return await _bridge().call_with_connection("postgres_mcp_list_databases")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/context")
async def db_context(
    objectType: str = "tables",
    schemaName: str | None = None,
) -> Any:
    args: dict[str, Any] = {"objectType": objectType}
    if schemaName:
        args["schemaName"] = schemaName
    try:
        return await _bridge().call_with_connection("postgres_mcp_db_context", args)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/query")
async def query(body: QueryBody) -> Any:
    args: dict[str, Any] = {"query": body.query}
    if body.maxResultRows is not None:
        args["maxResultRows"] = body.maxResultRows
    try:
        return await _bridge().call_with_connection("postgres_mcp_query", args)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/modify")
async def modify(body: ModifyBody) -> Any:
    try:
        return await _bridge().call_with_connection(
            "postgres_mcp_modify",
            {"statement": body.statement},
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/mcp/call")
async def mcp_call(body: ToolCallBody) -> Any:
    """Generic passthrough to any postgres-mcp tool."""
    bridge = _bridge()
    args = dict(body.arguments)
    if body.inject_connection_id and bridge.connection_id:
        args.setdefault("connectionId", bridge.connection_id)
    try:
        return await bridge.call(body.tool, args)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def main() -> None:
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    main()
