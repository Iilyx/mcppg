# mcppg

Тонкий запуск официального [microsoft/postgres-mcp](https://github.com/microsoft/postgres-mcp).

Вся работа с БД — **внутри MCP** (`postgres_mcp_query`, `postgres_mcp_modify`, schema tools…).  
Своего FastAPI / `db.py` нет.

## На другом ПК

```bash
git clone https://github.com/Iilyx/mcppg.git
cd mcppg
cp .env.example .env
# пропиши POSTGRES_MCP_CONNECTION_STRING

# нужен Node.js 22+ и uv
uv sync
```

## Запуск MCP

```bash
uv run mcppg-mcp
```

Или напрямую:

```bash
export POSTGRES_MCP_CONNECTION_STRING='postgresql://USER:PASSWORD@HOST:5432/DBNAME'
npx -y @microsoft/postgres-mcp run
```

## Cursor

`.cursor/mcp.json` → `uv run mcppg-mcp` (подхватит `.env`).

В чате (Agent mode): *«list tables in my postgres»* — агент сам дергает tools MCP.

## Env

| Variable | Required |
|----------|----------|
| `POSTGRES_MCP_CONNECTION_STRING` | yes |
| `POSTGRES_MCP_PROFILE_NAME` | no (`default`) |
| `POSTGRES_MCP_LOG` | no (`info`) |
