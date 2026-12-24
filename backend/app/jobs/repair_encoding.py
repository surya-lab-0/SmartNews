"""Repair mojibake (UTF-8 bytes misdecoded as Latin-1/Windows-1252) in stored articles.

Usage:
  cd backend
  .venv/bin/python -m app.jobs.repair_encoding --dry-run
  .venv/bin/python -m app.jobs.repair_encoding --apply
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
import socket
import sys

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

_BACKEND_ROOT = str(Path(__file__).resolve().parents[2])
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from app.config import get_settings
from app.models.article import Article
from app.utils.encoding import repair_mojibake_text

REPAIRABLE_FIELDS = (
    "title",
    "summary",
    "description",
    "content",
    "author",
    "publisher",
    "source",
)


@dataclass
class FieldDiff:
    field: str
    before: str
    after: str


@dataclass
class ArticleRepairPlan:
    article_id: int
    diffs: list[FieldDiff] = field(default_factory=list)


@dataclass
class RepairReport:
    scanned_count: int = 0
    affected_articles: int = 0
    repaired_articles: int = 0
    applied: bool = False
    plans: list[ArticleRepairPlan] = field(default_factory=list)


def repair_articles_encoding(db_session, apply: bool = False, limit: int | None = None) -> RepairReport:
    query = db_session.query(Article).order_by(Article.id.asc())
    if limit is not None and limit > 0:
        query = query.limit(limit)

    report = RepairReport(applied=apply)
    for article in query.yield_per(200):
        report.scanned_count += 1
        diffs: list[FieldDiff] = []
        for field_name in REPAIRABLE_FIELDS:
            current_val = getattr(article, field_name, None)
            if not current_val:
                continue
            fixed_val = repair_mojibake_text(current_val)
            if fixed_val is not None and fixed_val != current_val:
                diffs.append(FieldDiff(field=field_name, before=current_val, after=fixed_val))
                if apply:
                    setattr(article, field_name, fixed_val)

        if diffs:
            report.affected_articles += 1
            report.plans.append(ArticleRepairPlan(article_id=article.id, diffs=diffs))
            if apply:
                report.repaired_articles += 1

    if apply and report.repaired_articles > 0:
        db_session.commit()

    return report


def _create_resilient_session():
    settings = get_settings()
    db_url = settings.database_url
    if db_url.startswith("sqlite"):
        engine = create_engine(db_url, pool_pre_ping=True)
        return sessionmaker(bind=engine, autoflush=False, autocommit=False)

    import psycopg

    parsed = make_url(db_url)
    host = parsed.host or "localhost"
    port = parsed.port or 5432
    try:
        ipv4_addrs = [
            row[4][0]
            for row in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        ]
    except OSError:
        ipv4_addrs = []

    def _connect_pg():
        last_err: Exception | None = None
        for candidate_ip in ipv4_addrs or [None]:
            try:
                kwargs = {
                    "dbname": parsed.database,
                    "user": parsed.username,
                    "password": parsed.password,
                    "host": host,
                    "port": port,
                    "sslmode": (parsed.query or {}).get("sslmode", "require"),
                    "connect_timeout": 8,
                }
                if candidate_ip:
                    kwargs["hostaddr"] = candidate_ip
                return psycopg.connect(**kwargs)
            except Exception as exc:
                last_err = exc
        raise last_err if last_err else RuntimeError("Unable to connect to PostgreSQL")

    engine = create_engine("postgresql+psycopg://", creator=_connect_pg, pool_pre_ping=True)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _snippet(value: str, max_len: int = 120) -> str:
    compact = value.replace("\n", " ").strip()
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 3] + "..."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan and repair UTF-8 mojibake in stored articles.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write repaired text to the database (default is --dry-run).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without modifying the database (default).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional maximum number of articles to inspect.",
    )
    args = parser.parse_args(argv)
    apply_changes = bool(args.apply and not args.dry_run)

    session_factory = _create_resilient_session()
    with session_factory() as db:
        report = repair_articles_encoding(db, apply=apply_changes, limit=args.limit)

    mode_label = "APPLY" if report.applied else "DRY-RUN"
    print(f"[{mode_label}] scanned={report.scanned_count} affected={report.affected_articles} repaired={report.repaired_articles}")
    for plan in report.plans:
        cols = ",".join(diff.field for diff in plan.diffs)
        print(f"Article id={plan.article_id} cols=[{cols}]")
        for diff in plan.diffs:
            if diff.field in ("title", "summary"):
                print(f"  {diff.field} BEFORE: {_snippet(diff.before)!r}")
                print(f"  {diff.field} AFTER : {_snippet(diff.after)!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
