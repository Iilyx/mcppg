from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


def _env(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip():
            return value.strip().strip('"').strip("'")
    return default


@dataclass(frozen=True)
class Settings:
    database_url: str
    host: str
    port: int


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    database_url = _env(
        "DATABASE_URL",
        "POSTGRES_MCP_CONNECTION_STRING",
        "POSTGRES_URL",
    )
    if not database_url:
        raise EnvironmentError(
            "Set DATABASE_URL or POSTGRES_MCP_CONNECTION_STRING in .env"
        )
    return Settings(
        database_url=database_url,
        host=_env("HOST", default="0.0.0.0") or "0.0.0.0",
        port=int(_env("PORT", default="8000") or "8000"),
    )
