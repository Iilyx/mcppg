# Azure PostgreSQL MCP (FastAPI)

Python FastAPI backend with the **Microsoft Azure Database for PostgreSQL MCP Server** tools.

AI clients (Cursor, Claude, agents) talk to Postgres through MCP over HTTP. DB credentials come from `.env`.

## Tools

| Tool | Description |
|------|-------------|
| `get_databases` | List databases on the server |
| `get_schemas` | Table/column schemas for a database |
| `query_data` | Run read SQL |
| `update_values` | Insert / update |
| `create_table` | Create table |
| `drop_table` | Drop table |
| `get_server_config` | Azure flexible server config (Entra only) |
| `get_server_parameter` | Server parameter value (Entra only) |

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env — set PGHOST / PGUSER / PGPASSWORD / PGDATABASE
```

## Run

```bash
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
# or: python -m app.main
```

- Health: `http://localhost:8000/health`
- MCP: `http://localhost:8000/mcp`
- OpenAPI: `http://localhost:8000/docs`

## Cursor MCP config example

```json
{
  "mcpServers": {
    "azure-postgresql-mcp": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

Or stdio-style local launch via this repo’s env:

```json
{
  "mcpServers": {
    "azure-postgresql-mcp": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
      "env": {
        "PGHOST": "...",
        "PGUSER": "...",
        "PGPASSWORD": "...",
        "PGDATABASE": "postgres"
      }
    }
  }
}
```

## Env

| Variable | Required | Notes |
|----------|----------|-------|
| `PGHOST` | yes | Server hostname |
| `PGUSER` | yes | DB user |
| `PGPASSWORD` | yes* | *not needed if `AZURE_USE_AAD=True` |
| `PGDATABASE` | no | default `postgres` |
| `PGPORT` | no | default `5432` |
| `HOST` / `PORT` | no | HTTP bind, default `0.0.0.0:8000` |
| `AZURE_USE_AAD` | no | `True` for Entra auth |
| `AZURE_SUBSCRIPTION_ID` | with AAD | |
| `AZURE_RESOURCE_GROUP` | with AAD | |

Also accepts `POSTGRES_HOST`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` aliases.

## License

MCP tool logic adapted from Microsoft Azure Samples (MIT).
