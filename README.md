# mcppg — Microsoft postgres-mcp + Compose + uv

Обёртка над официальным [`@microsoft/postgres-mcp`](https://github.com/microsoft/postgres-mcp):
Postgres в Docker Compose, MCP в Node-контейнере, все секреты в `.env`, запуск через **uv**.

## Quick start

```bash
cd /Users/ilya_mac/mcppg
cp .env.example .env   # если ещё нет
uv sync
uv run --env-file .env mcppg up
```

Проверка env:

```bash
uv run --env-file .env mcppg env-check
```

## Cursor

Уже лежит `.cursor/mcp.json` — MCP стартует так:

```text
uv run --env-file .env mcppg mcp
```

Перезапусти Cursor / MCP servers после `uv sync`.

## Команды

| Команда | Что делает |
|---------|------------|
| `uv run --env-file .env mcppg up` | поднять Postgres |
| `uv run --env-file .env mcppg down` | остановить |
| `uv run --env-file .env mcppg down -v` | остановить + стереть volume |
| `uv run --env-file .env mcppg mcp` | stdio MCP (`@microsoft/postgres-mcp`) |
| `uv run --env-file .env mcppg ps` | статус |
| `uv run --env-file .env mcppg logs -f` | логи Postgres |

Эквивалент руками:

```bash
docker compose up -d db
docker compose run --rm -T mcp
```

## Env

| Variable | Назначение |
|----------|------------|
| `POSTGRES_USER` / `PASSWORD` / `DB` / `PORT` | контейнер `db` |
| `POSTGRES_MCP_CONNECTION_STRING` | URI для MCP (внутри compose хост = `db`) |
| `POSTGRES_MCP_PROFILE_NAME` | имя env-профиля (default `default`) |
| `POSTGRES_MCP_LOG` | `info` / `debug` |
| `POSTGRES_MCP_QUERY_TIMEOUT_MS` | таймаут запросов |

Под внешнюю БД (не compose) поменяй только строку:

```env
POSTGRES_MCP_CONNECTION_STRING=postgresql://user:pass@host:5432/dbname?sslmode=require
```

и при желании не поднимай `db`.

## Требования

- [uv](https://docs.astral.sh/uv/)
- Docker / Docker Compose
- Node **не нужен** на хосте — MCP крутится в `node:22` образе
