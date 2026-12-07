"""Load .env and run official @microsoft/postgres-mcp over stdio."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent


def main() -> None:
    load_dotenv(ROOT / ".env")

    conn = os.getenv("POSTGRES_MCP_CONNECTION_STRING")
    if not conn:
        print("Set POSTGRES_MCP_CONNECTION_STRING in .env", file=sys.stderr)
        raise SystemExit(1)

    npx = shutil.which("npx")
    if not npx:
        print("Install Node.js 22+ (npx required)", file=sys.stderr)
        raise SystemExit(1)

    os.execvpe(
        npx,
        [npx, "-y", "@microsoft/postgres-mcp", "run"],
        os.environ,
    )


if __name__ == "__main__":
    main()
