from __future__ import annotations

import os
import shutil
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
    connection_string: str
    profile_name: str
    host: str
    port: int
    npx_path: str


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    conn = _env("POSTGRES_MCP_CONNECTION_STRING", "DATABASE_URL")
    if not conn:
        raise EnvironmentError("Set POSTGRES_MCP_CONNECTION_STRING in .env")

    npx = shutil.which("npx")
    if not npx:
        raise EnvironmentError("npx not found — need Node.js 22+ in the image/PATH")

    return Settings(
        connection_string=conn,
        profile_name=_env("POSTGRES_MCP_PROFILE_NAME", default="default") or "default",
        host=_env("HOST", default="0.0.0.0") or "0.0.0.0",
        port=int(_env("PORT", default="8000") or "8000"),
        npx_path=npx,
    )
