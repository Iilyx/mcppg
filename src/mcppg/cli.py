"""uv entrypoint: compose + env for @microsoft/postgres-mcp."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import typer

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Microsoft postgres-mcp helpers (Docker Compose + .env via uv).",
)

ROOT = Path(__file__).resolve().parents[2]


def _docker() -> str:
    binary = shutil.which("docker")
    if not binary:
        typer.echo("docker not found in PATH", err=True)
        raise typer.Exit(1)
    return binary


def _compose(*args: str, check: bool = True, profiles: list[str] | None = None) -> int:
    cmd = [_docker(), "compose", "--project-directory", str(ROOT)]
    for profile in profiles or []:
        cmd.extend(["--profile", profile])
    cmd.extend(args)
    # MCP stdio must keep stdout clean — log commands to stderr
    typer.echo("$ " + " ".join(cmd), err=True)
    result = subprocess.run(cmd, cwd=ROOT)
    if check and result.returncode != 0:
        raise typer.Exit(result.returncode)
    return result.returncode


def _ensure_env_file() -> Path:
    env_path = ROOT / ".env"
    example = ROOT / ".env.example"
    if not env_path.exists():
        if example.exists():
            env_path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
            typer.echo(f"Created {env_path} from .env.example — edit credentials.")
        else:
            typer.echo("Missing .env and .env.example", err=True)
            raise typer.Exit(1)
    return env_path


@app.command("up")
def up(
    detach: bool = typer.Option(True, "--detach/--foreground", "-d/-f"),
) -> None:
    """Start Postgres (+ keep compose project ready for MCP)."""
    _ensure_env_file()
    args = ["up"]
    if detach:
        args.append("-d")
    args.append("db")
    _compose(*args)
    typer.echo(
        "Postgres is up. MCP: uv run --env-file .env mcppg mcp",
        err=True,
    )


@app.command("down")
def down(
    volumes: bool = typer.Option(False, "--volumes", "-v", help="Also drop pgdata"),
) -> None:
    """Stop compose stack."""
    args = ["down"]
    if volumes:
        args.append("-v")
    _compose(*args)


@app.command("ps")
def ps() -> None:
    """Show compose services."""
    _compose("ps")


@app.command("logs")
def logs(
    service: str = typer.Argument("db"),
    follow: bool = typer.Option(False, "--follow", "-f"),
) -> None:
    """Tail service logs."""
    args = ["logs"]
    if follow:
        args.append("-f")
    args.append(service)
    _compose(*args, check=False)


@app.command("mcp")
def mcp() -> None:
    """
    Run @microsoft/postgres-mcp over stdio (for Cursor / Claude).

    Uses POSTGRES_MCP_* from the environment / --env-file.
    """
    _ensure_env_file()
    if not os.getenv("POSTGRES_MCP_CONNECTION_STRING"):
        typer.echo(
            "POSTGRES_MCP_CONNECTION_STRING is empty. Set it in .env",
            err=True,
        )
        raise typer.Exit(1)

    # Ensure DB is up when connection targets compose service hostname `db`
    # or localhost-mapped port.
    _compose("up", "-d", "db")
    # -T: no TTY (required for MCP stdio); profile enables the mcp service
    raise typer.Exit(
        _compose(
            "run",
            "--rm",
            "-T",
            "mcp",
            check=False,
            profiles=["mcp"],
        )
    )


@app.command("env-check")
def env_check() -> None:
    """Print resolved env (password masked)."""
    _ensure_env_file()
    keys = [
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
        "POSTGRES_PORT",
        "POSTGRES_MCP_CONNECTION_STRING",
        "POSTGRES_MCP_PROFILE_NAME",
        "POSTGRES_MCP_LOG",
        "POSTGRES_MCP_QUERY_TIMEOUT_MS",
    ]
    for key in keys:
        value = os.getenv(key, "")
        if not value:
            shown = "<unset>"
        elif "PASSWORD" in key or "CONNECTION_STRING" in key:
            shown = "***"
        else:
            shown = value
        typer.echo(f"{key}={shown}")


if __name__ == "__main__":
    app()
