from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.agent import ask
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


class AskBody(BaseModel):
    message: str = Field(..., min_length=1)


@app.get("/health")
async def health() -> dict[str, Any]:
    b = _mcp()
    return {
        "status": "ok",
        "connection_id": b.connection_id,
        "mcp_pool_size": get_settings().mcp_pool_size,
        "db_user": b.db_user,
        "allowed_schemas": sorted(b.allowed_schemas),
        "scope_chars": len(b.scope_text or ""),
    }


@app.post("/ask")
async def ask_endpoint(body: AskBody) -> Any:
    """NL → LLM tools (parallel MCP pool) → answer."""
    try:
        return await ask(get_settings(), _mcp(), body.message)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
