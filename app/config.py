from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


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
    node_path_extra: str | None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    conn = _env("POSTGRES_MCP_CONNECTION_STRING", "DATABASE_URL")
    if not conn:
        raise EnvironmentError(
            "Set POSTGRES_MCP_CONNECTION_STRING (or DATABASE_URL) in .env"
        )

    # Prefer project-local Node if present (portable bootstrap), else PATH
    local_node_bin = ROOT / ".tools" / "node-v22.14.0-darwin-arm64" / "bin"
    search_path = os.environ.get("PATH", "")
    if local_node_bin.is_dir():
        search_path = f"{local_node_bin}:{search_path}"

    npx = shutil.which("npx", path=search_path)
    if not npx:
        raise EnvironmentError(
            "npx not found. Install Node.js 22+ or put it under .tools/"
        )

    return Settings(
        connection_string=conn,
        profile_name=_env("POSTGRES_MCP_PROFILE_NAME", default="default") or "default",
        host=_env("HOST", default="0.0.0.0") or "0.0.0.0",
        port=int(_env("PORT", default="8000") or "8000"),
        npx_path=npx,
        node_path_extra=str(local_node_bin) if local_node_bin.is_dir() else None,
    )
