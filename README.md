# mcppg

Два процесса над **уже существующей** Postgres:

1. **FastAPI** — HTTP, шлёшь запрос → получаешь JSON  
2. **@microsoft/postgres-mcp** — MCP для Cursor/агентов (Node через `npx`)

`uv` только для Python venv / зависимостей. Compose/локальная БД не нужны.

## На другом ПК

```bash
git clone https://github.com/Iilyx/mcppg.git
cd mcppg
cp .env.example .env
# пропиши DATABASE_URL и POSTGRES_MCP_CONNECTION_STRING на свою БД

uv sync
```

Нужны: **Python 3.12+**, **uv**, для MCP ещё **Node.js 22+** (`npx`).

## FastAPI

```bash
uv run mcppg-api
# или:
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- `GET  /health`
- `GET  /databases`
- `GET  /schemas?schema=public`
- `POST /query` — body: `{"sql":"SELECT 1","allow_write":false,"limit":200}`
- docs: `http://localhost:8000/docs`

Пример:

```bash
curl -s http://127.0.0.1:8000/health
curl -s -X POST http://127.0.0.1:8000/query \
  -H 'content-type: application/json' \
  -d '{"sql":"SELECT current_database()"}'
```

## Microsoft postgres-mcp

```bash
uv run mcppg-mcp
```

Cursor: `.cursor/mcp.json` уже указывает на `uv run mcppg-mcp` (подхватит `.env` из корня проекта).

## Env

| Variable | Кто читает |
|----------|------------|
| `DATABASE_URL` | FastAPI (и MCP fallback) |
| `POSTGRES_MCP_CONNECTION_STRING` | Microsoft MCP (и FastAPI fallback) |
| `HOST` / `PORT` | FastAPI bind |
