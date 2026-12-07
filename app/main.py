from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.mcp_bridge import PostgresMCP

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

mcp: PostgresMCP | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global mcp
    bridge = PostgresMCP(get_settings())
    await bridge.start()
    mcp = bridge
    try:
        yield
    finally:
        await bridge.stop()
        mcp = None


app = FastAPI(title="mcppg", lifespan=lifespan)


def _mcp() -> PostgresMCP:
    if mcp is None:
        raise HTTPException(status_code=503, detail="MCP not ready")
    return mcp


class QueryBody(BaseModel):
    query: str = Field(..., min_length=1)


class CallBody(BaseModel):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "connection_id": _mcp().connection_id}


@app.post("/query")
async def query(body: QueryBody) -> Any:
    try:
        return await _mcp().call_db("postgres_mcp_query", {"query": body.query})
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/mcp/call")
async def mcp_call(body: CallBody) -> Any:
    b = _mcp()
    args = dict(body.arguments)
    if b.connection_id:
        args.setdefault("connectionId", b.connection_id)
    try:
        return await b.call(body.tool, args)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
