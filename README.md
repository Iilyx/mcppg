# mcppg

FastAPI → `@microsoft/postgres-mcp` → Postgres.

## Local

```bash
cp .env.example .env
uv venv
source .venv/bin/activate
uv pip install -r requirements.txt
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
