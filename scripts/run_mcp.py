"""Launch official @microsoft/postgres-mcp (Node) with .env loaded via uv."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    load_dotenv(ROOT / ".env")

    conn = os.getenv("POSTGRES_MCP_CONNECTION_STRING") or os.getenv("DATABASE_URL")
    if not conn:
        print(
            "Set POSTGRES_MCP_CONNECTION_STRING or DATABASE_URL in .env",
            file=sys.stderr,
        )
        raise SystemExit(1)

    os.environ["POSTGRES_MCP_CONNECTION_STRING"] = conn
    os.environ.setdefault("POSTGRES_MCP_PROFILE_NAME", "default")

    npx = shutil.which("npx")
    if not npx:
        print(
            "npx not found. Install Node.js 22+ to run @microsoft/postgres-mcp",
            file=sys.stderr,
        )
        raise SystemExit(1)

    os.execvpe(
        npx,
        [npx, "-y", "@microsoft/postgres-mcp", "run"],
        os.environ,
    )


if __name__ == "__main__":
    main()
