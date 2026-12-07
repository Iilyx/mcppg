from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    connection_string: str
    profile_name: str
    npx_path: str


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    conn = (os.getenv("POSTGRES_MCP_CONNECTION_STRING") or "").strip()
    if not conn:
        raise EnvironmentError("POSTGRES_MCP_CONNECTION_STRING is required")
    npx = shutil.which("npx")
    if not npx:
        raise EnvironmentError("npx not found")
    return Settings(
        connection_string=conn,
        profile_name=(os.getenv("POSTGRES_MCP_PROFILE_NAME") or "default").strip(),
        npx_path=npx,
    )
