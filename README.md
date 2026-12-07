# mcppg

HTTP API для **твоего проекта**: FastAPI → MCP-клиент → [`@microsoft/postgres-mcp`](https://github.com/microsoft/postgres-mcp) → твоя Postgres.

Своего SQL-драйвера нет: запросы идут через tools MCP (`postgres_mcp_query`, `postgres_mcp_modify`, …).

```
твой код / curl
      │  HTTP
      ▼
   FastAPI (этот репо)
      │  MCP stdio
      ▼
@microsoft/postgres-mcp (npx)
      │
      ▼
  твоя Postgres
```

## Требования

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Node.js 22+ (`npx`)
- Уже существующая Postgres + connection string в `.env`

## Setup

```bash
git clone https://github.com/Iilyx/mcppg.git
cd mcppg
cp .env.example .env
# пропиши POSTGRES_MCP_CONNECTION_STRING

uv sync
uv run mcppg-api
```

## HTTP

| Method | Path | Что делает |
|--------|------|------------|
| GET | `/health` | статус MCP session / connectionId |
| GET | `/tools` | список tools MCP |
| GET | `/databases` | `postgres_mcp_list_databases` |
| GET | `/context?objectType=tables` | `postgres_mcp_db_context` |
| POST | `/query` | `postgres_mcp_query` |
| POST | `/modify` | `postgres_mcp_modify` |
| POST | `/mcp/call` | любой tool MCP |

```bash
curl -s http://127.0.0.1:8000/health

curl -s -X POST http://127.0.0.1:8000/query \
  -H 'content-type: application/json' \
  -d '{"query":"SELECT current_database(), now()"}'

curl -s -X POST http://127.0.0.1:8000/mcp/call \
  -H 'content-type: application/json' \
  -d '{"tool":"postgres_mcp_list_databases","arguments":{}}'
```

OpenAPI: `http://127.0.0.1:8000/docs`
