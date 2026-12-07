# mcppg

FastAPI → `@microsoft/postgres-mcp` → Postgres. Run in Docker.

```bash
cp .env.example .env   # set POSTGRES_MCP_CONNECTION_STRING
docker compose up --build -d
```

- `GET /health`
- `POST /query` `{"query":"SELECT 1"}`
- `POST /mcp/call` `{"tool":"...","arguments":{}}`
- `/docs`
