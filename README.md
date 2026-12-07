# mcppg

```
запрос → FastAPI /ask → LLM → tools @microsoft/postgres-mcp → Postgres → ответ
```

## Local

```bash
cp .env.example .env
# POSTGRES_MCP_CONNECTION_STRING + VISION_API_KEY / VISION_MODEL / VISION_API_BASE_URL

uv venv
source .venv/bin/activate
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

- `GET /health`
- `POST /ask`
- `/docs`
