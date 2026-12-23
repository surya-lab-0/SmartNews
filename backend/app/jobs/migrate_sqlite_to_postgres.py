"""Safe, idempotent data migration from local SQLite smartnews.db to Neon PostgreSQL.

Usage (from backend/):
    .venv/bin/python -m app.jobs.migrate_sqlite_to_postgres
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
import sqlite3
from typing import Any

import sqlalchemy as sa
from sqlalchemy import Boolean, DateTime, text

from app.config import get_settings
from app.database.base import Base
from app.database.session import create_db_engine, normalize_database_url
import app.models  # noqa: F401

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_SQLITE_PATH = Path(__file__).resolve().parents[2] / "smartnews.db"

MIGRATION_TABLES_ORDER: tuple[str, ...] = (
    "categories",
    "subscribers",
    "subscriber_preferences",
    "subscriber_delivery_settings",
    "articles",
    "article_categories",
    "collection_logs",
    "feed_collection_logs",
    "extraction_attempt_logs",
    "newsletter_logs",
    "email_delivery_logs",
    "newsletter_selection_logs",
    "authentication_sessions",
    "email_verification_tokens",
)


def _coerce_value(col: sa.Column, val: Any) -> Any:
    if val is None:
        return None
    if isinstance(col.type, Boolean):
        return bool(val)
    if isinstance(col.type, DateTime):
        if isinstance(val, datetime):
            return val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
        if isinstance(val, str):
            parsed = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return val


def _read_sqlite_rows(conn: sqlite3.Connection, table_name: str, sa_table: sa.Table) -> list[dict[str, Any]]:
    cur = conn.execute(f'SELECT * FROM "{table_name}" ORDER BY id ASC')
    col_names = [desc[0] for desc in cur.description]
    sa_cols = {c.name: c for c in sa_table.columns}
    rows: list[dict[str, Any]] = []
    for raw_row in cur.fetchall():
        record: dict[str, Any] = {}
        for idx, name in enumerate(col_names):
            if name in sa_cols:
                record[name] = _coerce_value(sa_cols[name], raw_row[idx])
        rows.append(record)
    return rows


def _reset_postgres_sequences(target_conn: sa.Connection) -> None:
    if target_conn.dialect.name != "postgresql":
        return
    for table_name in MIGRATION_TABLES_ORDER:
        target_conn.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('{table_name}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table_name}), 1), "
                f"(SELECT MAX(id) IS NOT NULL FROM {table_name}))"
            )
        )


def migrate_sqlite_to_target(
    *,
    sqlite_path: Path = DEFAULT_SQLITE_PATH,
    target_database_url: str | None = None,
) -> dict[str, dict[str, int]]:
    """Copy rows from SQLite into the target database without overwriting existing records."""
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {sqlite_path}")

    settings = get_settings()
    target_url = normalize_database_url(target_database_url or settings.database_url)
    if target_url.startswith("sqlite") and Path(target_url.replace("sqlite:///", "", 1)).resolve() == sqlite_path.resolve():
        raise ValueError("Target DATABASE_URL points to the same SQLite file as the source.")

    target_engine = create_db_engine(target_url)
    src_conn = sqlite3.connect(str(sqlite_path))

    stats: dict[str, dict[str, int]] = {}
    id_maps: dict[str, dict[int, int]] = {t: {} for t in MIGRATION_TABLES_ORDER}
    deferred_article_dups: list[tuple[int, int]] = []

    try:
        src_tables = {
            r[0]
            for r in src_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

        with target_engine.begin() as tgt_conn:
            for table_name in MIGRATION_TABLES_ORDER:
                if table_name not in src_tables:
                    stats[table_name] = {"source": 0, "inserted": 0, "skipped": 0}
                    continue

                sa_table = Base.metadata.tables[table_name]
                rows = _read_sqlite_rows(src_conn, table_name, sa_table)
                inserted = 0
                skipped = 0

                # Preload natural keys in target so re-runs are 100% idempotent and non-destructive.
                existing_key_to_id: dict[Any, int] = {}
                if table_name == "categories":
                    for row_id, name in tgt_conn.execute(sa.select(sa_table.c.id, sa_table.c.category_name)):
                        existing_key_to_id[name] = row_id
                elif table_name == "subscribers":
                    for row_id, email in tgt_conn.execute(sa.select(sa_table.c.id, sa_table.c.email)):
                        existing_key_to_id[email] = row_id
                elif table_name == "articles":
                    for row_id, can_url in tgt_conn.execute(sa.select(sa_table.c.id, sa_table.c.canonical_url)):
                        existing_key_to_id[can_url] = row_id
                elif table_name == "subscriber_preferences":
                    for row_id, sid, cid in tgt_conn.execute(
                        sa.select(sa_table.c.id, sa_table.c.subscriber_id, sa_table.c.category_id)
                    ):
                        existing_key_to_id[(sid, cid)] = row_id
                elif table_name == "subscriber_delivery_settings":
                    for row_id, sid in tgt_conn.execute(
                        sa.select(sa_table.c.id, sa_table.c.subscriber_id)
                    ):
                        existing_key_to_id[sid] = row_id
                elif table_name == "article_categories":
                    for row_id, aid, cid in tgt_conn.execute(
                        sa.select(sa_table.c.id, sa_table.c.article_id, sa_table.c.category_id)
                    ):
                        existing_key_to_id[(aid, cid)] = row_id
                elif table_name == "newsletter_logs":
                    for row_id, sid, freq, p_start, p_end in tgt_conn.execute(
                        sa.select(
                            sa_table.c.id,
                            sa_table.c.subscriber_id,
                            sa_table.c.frequency,
                            sa_table.c.period_start,
                            sa_table.c.period_end,
                        )
                    ):
                        existing_key_to_id[(sid, freq, p_start, p_end)] = row_id
                elif table_name == "email_delivery_logs":
                    for row_id, sid, aid in tgt_conn.execute(
                        sa.select(sa_table.c.id, sa_table.c.subscriber_id, sa_table.c.article_id)
                    ):
                        existing_key_to_id[(sid, aid)] = row_id
                elif table_name == "authentication_sessions":
                    for row_id, tok in tgt_conn.execute(
                        sa.select(sa_table.c.id, sa_table.c.session_token_hash)
                    ):
                        existing_key_to_id[tok] = row_id
                elif table_name == "email_verification_tokens":
                    for row_id, tok in tgt_conn.execute(
                        sa.select(sa_table.c.id, sa_table.c.token_hash)
                    ):
                        existing_key_to_id[tok] = row_id

                existing_ids = {
                    r[0] for r in tgt_conn.execute(sa.select(sa_table.c.id)).fetchall()
                }
                next_free_id = (max(existing_ids) + 1) if existing_ids else 1
                pending_batch: list[dict[str, Any]] = []

                for raw in rows:
                    src_id = raw["id"]
                    payload = dict(raw)

                    # Remap foreign keys using id_maps from already-migrated parent tables.
                    if "subscriber_id" in payload and payload["subscriber_id"] is not None:
                        payload["subscriber_id"] = id_maps["subscribers"].get(
                            payload["subscriber_id"], payload["subscriber_id"]
                        )
                    if "category_id" in payload and payload["category_id"] is not None:
                        payload["category_id"] = id_maps["categories"].get(
                            payload["category_id"], payload["category_id"]
                        )
                    if "article_id" in payload and payload["article_id"] is not None:
                        payload["article_id"] = id_maps["articles"].get(
                            payload["article_id"], payload["article_id"]
                        )
                    if "collection_log_id" in payload and payload["collection_log_id"] is not None:
                        payload["collection_log_id"] = id_maps["collection_logs"].get(
                            payload["collection_log_id"], payload["collection_log_id"]
                        )
                    if "newsletter_log_id" in payload and payload["newsletter_log_id"] is not None:
                        payload["newsletter_log_id"] = id_maps["newsletter_logs"].get(
                            payload["newsletter_log_id"], payload["newsletter_log_id"]
                        )

                    # Check natural uniqueness before inserting.
                    nat_key: Any = None
                    if table_name == "categories":
                        nat_key = payload["category_name"]
                    elif table_name == "subscribers":
                        nat_key = payload["email"]
                    elif table_name == "articles":
                        nat_key = payload["canonical_url"]
                    elif table_name == "subscriber_preferences":
                        nat_key = (payload["subscriber_id"], payload["category_id"])
                    elif table_name == "subscriber_delivery_settings":
                        nat_key = payload["subscriber_id"]
                    elif table_name == "article_categories":
                        nat_key = (payload["article_id"], payload["category_id"])
                    elif table_name == "newsletter_logs":
                        nat_key = (
                            payload["subscriber_id"],
                            payload["frequency"],
                            payload["period_start"],
                            payload["period_end"],
                        )
                    elif table_name == "email_delivery_logs":
                        nat_key = (payload["subscriber_id"], payload["article_id"])
                    elif table_name == "authentication_sessions":
                        nat_key = payload["session_token_hash"]
                    elif table_name == "email_verification_tokens":
                        nat_key = payload["token_hash"]

                    if nat_key is not None and nat_key in existing_key_to_id:
                        id_maps[table_name][src_id] = existing_key_to_id[nat_key]
                        skipped += 1
                        continue

                    if table_name in ("collection_logs", "feed_collection_logs", "extraction_attempt_logs", "newsletter_selection_logs") and src_id in existing_ids:
                        id_maps[table_name][src_id] = src_id
                        skipped += 1
                        continue

                    if payload["id"] in existing_ids:
                        payload["id"] = next_free_id
                        next_free_id += 1
                    existing_ids.add(payload["id"])

                    orig_dup_of = None
                    if table_name == "articles" and payload.get("duplicate_of_id") is not None:
                        orig_dup_of = payload["duplicate_of_id"]
                        payload["duplicate_of_id"] = None

                    pending_batch.append(payload)
                    id_maps[table_name][src_id] = payload["id"]
                    if nat_key is not None:
                        existing_key_to_id[nat_key] = payload["id"]
                    if orig_dup_of is not None:
                        deferred_article_dups.append((payload["id"], orig_dup_of))
                    inserted += 1

                for chunk_start in range(0, len(pending_batch), 250):
                    tgt_conn.execute(
                        sa_table.insert(), pending_batch[chunk_start : chunk_start + 250]
                    )

                stats[table_name] = {
                    "source": len(rows),
                    "inserted": inserted,
                    "skipped": skipped,
                }

            if deferred_article_dups:
                articles_table = Base.metadata.tables["articles"]
                for new_art_id, old_dup_id in deferred_article_dups:
                    mapped_dup = id_maps["articles"].get(old_dup_id)
                    if mapped_dup is not None:
                        tgt_conn.execute(
                            articles_table.update()
                            .where(articles_table.c.id == new_art_id)
                            .values(duplicate_of_id=mapped_dup)
                        )

            _reset_postgres_sequences(tgt_conn)

        return stats
    finally:
        src_conn.close()
        target_engine.dispose()


def main() -> None:
    report = migrate_sqlite_to_target()
    for table_name, counts in report.items():
        logger.info(
            "%-30s source=%d inserted=%d skipped=%d",
            table_name,
            counts["source"],
            counts["inserted"],
            counts["skipped"],
        )


if __name__ == "__main__":
    main()
