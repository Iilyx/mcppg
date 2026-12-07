# mcppg

```
запрос → FastAPI /ask → LLM → parallel MCP tools → Postgres → ответ
```

Без кэша схемы: агент сам тянет schema/comments через tools.  
Параллельные tool calls идут через пул MCP-сессий (`MCP_POOL_SIZE`).

## Local

```bash
cp .env.example .env
uv venv && source .venv/bin/activate
uv pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Docker

```bash
docker compose up --build -d
```

## Ask

```bash
curl -s -X POST http://localhost:8000/ask \
  -H 'content-type: application/json' \
  -d '{"message":"Какие таблицы есть в базе?"}'
```

## Env

| Var | Meaning |
|-----|---------|
| `POSTGRES_MCP_CONNECTION_STRING` | DB |
| `VISION_API_KEY` / `VISION_MODEL` / `VISION_API_BASE_URL` | LLM |
| `AGENT_MAX_ROUNDS` | max LLM rounds (default 6) |
| `MCP_POOL_SIZE` | parallel MCP workers (default 3) |
