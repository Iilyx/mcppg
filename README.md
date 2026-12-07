# mcppg

FastAPI → [`@microsoft/postgres-mcp`](https://github.com/microsoft/postgres-mcp) → твоя Postgres.

Всё в Docker. Своего SQL-слоя нет.

## Run

```bash
cp .env.example .env
# POSTGRES_MCP_CONNECTION_STRING=postgresql://user:pass@host.docker.internal:5432/db

docker compose up --build -d
```

- health: `http://localhost:8000/health`
- docs: `http://localhost:8000/docs`

```bash
curl -s -X POST http://localhost:8000/query \
  -H 'content-type: application/json' \
  -d '{"query":"SELECT current_database()"}'
```

| Path | Tool |
|------|------|
| `POST /query` | `postgres_mcp_query` |
| `POST /modify` | `postgres_mcp_modify` |
| `POST /mcp/call` | любой tool MCP |

`host.docker.internal` — Postgres на хосте. Для удалённой БД укажи её host в URI.
