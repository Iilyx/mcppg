"""
FastAPI backend that hosts Microsoft Azure PostgreSQL MCP tools over HTTP.

Endpoints:
  GET  /health  — DB connectivity check
  /mcp          — MCP streamable HTTP endpoint (Cursor / Claude / agents)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.resources import FunctionResource

from app.azure_postgresql_mcp import AzurePostgreSQLMCP
from app.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("mcppg")

settings = get_settings()

mcp = FastMCP("azure-postgresql-mcp", stateless_http=True)
# Serve MCP at the mount root so public URL is /mcp (not /mcp/mcp)
mcp.settings.streamable_http_path = "/"
mcp.settings.host = settings.host
mcp.settings.port = settings.port
# Allow non-localhost clients when bound on 0.0.0.0
mcp.settings.transport_security.enable_dns_rebinding_protection = False

azure_pg = AzurePostgreSQLMCP(settings)

mcp.add_tool(azure_pg.get_databases)
mcp.add_tool(azure_pg.get_schemas)
mcp.add_tool(azure_pg.query_data)
mcp.add_tool(azure_pg.update_values)
mcp.add_tool(azure_pg.create_table)
mcp.add_tool(azure_pg.drop_table)
mcp.add_tool(azure_pg.get_server_config)
mcp.add_tool(azure_pg.get_server_parameter)

mcp.add_resource(
    FunctionResource(
        name=azure_pg.get_dbs_resource_uri(),
        uri=azure_pg.get_dbs_resource_uri(),
        description="List of databases in the server",
        mime_type="application/json",
        fn=azure_pg.get_databases_resource,
    )
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info(
        "Azure PostgreSQL MCP ready (host=%s db=%s aad=%s)",
        settings.pg_host,
        settings.pg_database,
        settings.azure_use_aad,
    )
    logger.info("MCP endpoint: http://%s:%s/mcp", settings.host, settings.port)
    yield


app = FastAPI(
    title="Azure PostgreSQL MCP",
    description="Microsoft Azure Database for PostgreSQL MCP server on FastAPI",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    try:
        return azure_pg.health_check()
    except Exception as exc:
        logger.exception("Health check failed")
        return JSONResponse(
            status_code=503,
            content={"status": "error", "detail": str(exc)},
        )


@app.get("/")
async def root():
    return {
        "service": "azure-postgresql-mcp",
        "mcp": "/mcp",
        "health": "/health",
        "docs": "/docs",
    }


app.mount("/mcp", mcp.streamable_http_app())


def main() -> None:
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    main()
