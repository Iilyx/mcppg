from __future__ import annotations

import re
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings

_WRITE_START = re.compile(
    r"^\s*(insert|update|delete|alter|drop|create|truncate|grant|revoke|copy)\b",
    re.IGNORECASE,
)


def connect() -> psycopg.Connection:
    return psycopg.connect(get_settings().database_url, row_factory=dict_row)


def health_check() -> dict[str, Any]:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database() AS database, version() AS version")
            row = cur.fetchone() or {}
    return {"status": "ok", **row}


def list_databases() -> list[str]:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT datname FROM pg_database "
                "WHERE datistemplate = false ORDER BY datname"
            )
            return [r["datname"] for r in cur.fetchall()]


def list_schemas(schema: str = "public") -> list[dict[str, Any]]:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_schema, table_name, column_name, data_type,
                       is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = %s
                ORDER BY table_name, ordinal_position
                """,
                (schema,),
            )
            return list(cur.fetchall())


def run_query(sql: str, *, allow_write: bool = False, limit: int = 200) -> dict[str, Any]:
    sql = sql.strip().rstrip(";")
    if not sql:
        raise ValueError("sql is empty")
    if not allow_write and _WRITE_START.match(sql):
        raise ValueError("Write SQL blocked. Set allow_write=true to execute.")

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            if cur.description is None:
                conn.commit()
                return {
                    "ok": True,
                    "rowcount": cur.rowcount,
                    "columns": [],
                    "rows": [],
                }
            rows = cur.fetchmany(limit)
            columns = [d.name for d in cur.description]
            return {
                "ok": True,
                "rowcount": len(rows),
                "truncated": len(rows) >= limit,
                "columns": columns,
                "rows": rows,
            }
