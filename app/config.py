"""Load PostgreSQL / Azure settings from environment (.env supported)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name, default)
    if value is None:
        return None
    return value.strip().strip('"').strip("'")


@dataclass(frozen=True)
class Settings:
    pg_host: str
    pg_user: str
    pg_password: str | None
    pg_database: str
    pg_port: int
    azure_use_aad: bool
    azure_subscription_id: str | None
    azure_resource_group: str | None
    host: str
    port: int


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    pg_host = _env("PGHOST") or _env("POSTGRES_HOST")
    pg_user = _env("PGUSER") or _env("POSTGRES_USER")
    pg_password = _env("PGPASSWORD") or _env("POSTGRES_PASSWORD")
    pg_database = (
        _env("PGDATABASE")
        or _env("POSTGRES_DB")
        or _env("POSTGRES_DATABASE")
        or "postgres"
    )
    pg_port = int(_env("PGPORT") or _env("POSTGRES_PORT") or "5432")
    azure_use_aad = (_env("AZURE_USE_AAD") or "False").lower() in {
        "1",
        "true",
        "yes",
    }

    missing: list[str] = []
    if not pg_host:
        missing.append("PGHOST")
    if not pg_user:
        missing.append("PGUSER")
    if not azure_use_aad and not pg_password:
        missing.append("PGPASSWORD")
    if azure_use_aad:
        if not _env("AZURE_SUBSCRIPTION_ID"):
            missing.append("AZURE_SUBSCRIPTION_ID")
        if not _env("AZURE_RESOURCE_GROUP"):
            missing.append("AZURE_RESOURCE_GROUP")
    if missing:
        raise EnvironmentError(
            "Missing required environment variables: " + ", ".join(missing)
        )

    return Settings(
        pg_host=pg_host,  # type: ignore[arg-type]
        pg_user=pg_user,  # type: ignore[arg-type]
        pg_password=pg_password,
        pg_database=pg_database,
        pg_port=pg_port,
        azure_use_aad=azure_use_aad,
        azure_subscription_id=_env("AZURE_SUBSCRIPTION_ID"),
        azure_resource_group=_env("AZURE_RESOURCE_GROUP"),
        host=_env("HOST") or "0.0.0.0",
        port=int(_env("PORT") or "8000"),
    )
