# mcppg

FastAPI → `@microsoft/postgres-mcp` → Postgres.

## Env (uv)

```bash
cp .env.example .env
# POSTGRES_MCP_CONNECTION_STRING=...

uv venv
source .venv/bin/activate
uv sync

# нужен Node 22+ (npx)
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Docker

```bash
cp .env.example .env
docker compose up --build -d
```

## API

- `GET /health`
- `POST /query` `{"query":"SELECT 1"}`
- `POST /mcp/call` `{"tool":"...","arguments":{}}`
- `/docs`
