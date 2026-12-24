"""Create a timestamped pg_dump backup using Neon's direct (non-pooled) connection URL.

Usage:
    cd backend
    DIRECT_DATABASE_URL="postgresql://..." .venv/bin/python -m app.jobs.backup_neon

If DIRECT_DATABASE_URL is omitted, falls back to DATABASE_URL (automatically stripping
Neon's `-pooler` hostname suffix when present so pg_dump connects directly).
Dumps are saved into `./backups/` (gitignored) and credentials are never printed.
"""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlparse, urlunparse

from app.config import get_settings


def derive_direct_postgres_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip().strip("'\"")
    if cleaned.lower().startswith("psql "):
        cleaned = cleaned[5:].strip().strip("'\"")
    if cleaned.startswith("postgresql+psycopg://"):
        cleaned = "postgresql://" + cleaned[len("postgresql+psycopg://") :]
    elif cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://") :]

    parsed = urlparse(cleaned)
    if parsed.scheme != "postgresql":
        raise ValueError("Neon pg_dump backup requires a PostgreSQL connection URL.")

    host = parsed.hostname or ""
    direct_host = host.replace("-pooler.", ".", 1) if "-pooler." in host else host
    port = parsed.port or 5432
    userinfo = ""
    if parsed.username:
        userinfo = parsed.username
        if parsed.password is not None:
            userinfo += f":{parsed.password}"
        userinfo += "@"
    netloc = f"{userinfo}{direct_host}:{port}"
    parsed = parsed._replace(netloc=netloc)
    return urlunparse(parsed)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a pg_dump backup of Neon PostgreSQL.")
    parser.add_argument(
        "--output-dir",
        default="backups",
        help="Directory to write .dump backup files (default: ./backups, gitignored).",
    )
    args = parser.parse_args()

    pg_dump_bin = shutil.which("pg_dump")
    if not pg_dump_bin:
        print("Error: pg_dump not found on PATH. Install PostgreSQL client tools (e.g. brew install libpq).")
        return 1

    raw_url = (
        os.environ.get("DIRECT_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
        or get_settings().database_url
        or ""
    )
    if not raw_url:
        print("Error: Set DIRECT_DATABASE_URL or DATABASE_URL in the environment before running backup.")
        return 1

    direct_url = derive_direct_postgres_url(raw_url)
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dump_path = out_dir / f"auvyrix-neon-{ts}.dump"

    cmd = [
        pg_dump_bin,
        "--format=custom",
        "--no-owner",
        "--no-acl",
        f"--file={dump_path}",
        direct_url,
    ]
    env = dict(os.environ)
    env.pop("PGPORT", None)
    env.setdefault("PGCONNECT_TIMEOUT", "15")
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        if dump_path.exists():
            dump_path.unlink()
        print("pg_dump failed:", (res.stderr or "unknown error").strip())
        return res.returncode

    print(f"Backup created successfully: {dump_path} ({dump_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
