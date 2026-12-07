from __future__ import annotations

from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app import db
from app.config import get_settings

app = FastAPI(
    title="mcppg",
    description="HTTP API over your existing Postgres (+ Microsoft postgres-mcp separately)",
    version="0.2.0",
)


class QueryRequest(BaseModel):
    sql: str = Field(..., min_length=1, description="SQL statement")
    allow_write: bool = Field(
        False, description="Allow INSERT/UPDATE/DELETE/DDL"
    )
    limit: int = Field(200, ge=1, le=5000)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": "mcppg",
        "health": "/health",
        "docs": "/docs",
        "query": "POST /query",
        "databases": "GET /databases",
        "schemas": "GET /schemas",
    }


@app.get("/health")
def health() -> dict[str, Any]:
    try:
        return db.health_check()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/databases")
def databases() -> dict[str, list[str]]:
    try:
        return {"databases": db.list_databases()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/schemas")
def schemas(schema: str = "public") -> dict[str, Any]:
    try:
        rows = db.list_schemas(schema)
        return {"schema": schema, "columns": rows}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/query")
def query(body: QueryRequest) -> dict[str, Any]:
    try:
        return db.run_query(
            body.sql,
            allow_write=body.allow_write,
            limit=body.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    main()
