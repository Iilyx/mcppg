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
    vision_api_key: str | None
    vision_model: str
    vision_api_base_url: str | None
    agent_max_rounds: int
    mcp_pool_size: int
    scope_max_chars: int


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    conn = (os.getenv("POSTGRES_MCP_CONNECTION_STRING") or "").strip()
    if not conn:
        raise EnvironmentError("POSTGRES_MCP_CONNECTION_STRING is required")
    npx = shutil.which("npx")
    if not npx:
        raise EnvironmentError("npx not found")
    base = (os.getenv("VISION_API_BASE_URL") or "").strip() or None
    return Settings(
        connection_string=conn,
        profile_name=(os.getenv("POSTGRES_MCP_PROFILE_NAME") or "default").strip(),
        npx_path=npx,
        vision_api_key=(os.getenv("VISION_API_KEY") or "").strip() or None,
        vision_model=(os.getenv("VISION_MODEL") or "gpt-4.1-mini").strip(),
        vision_api_base_url=base,
        agent_max_rounds=max(1, int(os.getenv("AGENT_MAX_ROUNDS") or "6")),
        mcp_pool_size=max(1, int(os.getenv("MCP_POOL_SIZE") or "3")),
        scope_max_chars=max(1000, int(os.getenv("SCOPE_MAX_CHARS") or "20000")),
    )
