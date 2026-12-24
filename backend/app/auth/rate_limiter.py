from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import SessionLocal, get_db
from app.models.auth import RateLimitHit


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class DatabaseRateLimiter:
    """Shared database-backed sliding-window rate limiter safe across serverless instances."""

    def reset(self, db: Session | None = None) -> None:
        owns_session = db is None
        session = db or SessionLocal()
        try:
            session.query(RateLimitHit).delete(synchronize_session=False)
            session.commit()
        except Exception:
            session.rollback()
        finally:
            if owns_session:
                session.close()

    def check(
        self,
        key: str,
        max_requests: int,
        window_seconds: int,
        db: Session | None = None,
    ) -> None:
        owns_session = db is None
        session = db or SessionLocal()
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(seconds=window_seconds)
        try:
            # Prune expired hits for this bucket
            (
                session.query(RateLimitHit)
                .filter(
                    RateLimitHit.bucket_key == key,
                    RateLimitHit.created_at <= cutoff,
                )
                .delete(synchronize_session=False)
            )
            current_count, oldest_ts = (
                session.query(
                    func.count(RateLimitHit.id),
                    func.min(RateLimitHit.created_at),
                )
                .filter(RateLimitHit.bucket_key == key)
                .one()
            )
            if (current_count or 0) >= max_requests:
                if oldest_ts is not None:
                    oldest_utc = _as_utc(oldest_ts)
                    remaining = (oldest_utc + timedelta(seconds=window_seconds) - now).total_seconds()
                    retry_after = max(1, int(remaining) + 1)
                else:
                    retry_after = max(1, int(window_seconds))
                session.commit()
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a moment and try again.",
                    headers={"Retry-After": str(retry_after)},
                )

            session.add(RateLimitHit(bucket_key=key, created_at=now))
            session.commit()
        finally:
            if owns_session:
                session.close()


rate_limiter = DatabaseRateLimiter()


def enforce_rate_limit(
    scope: str,
    key_part: str,
    max_requests: int = 15,
    window_seconds: int = 60,
    db: Session | None = None,
) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    rate_limiter.check(f"{scope}:{key_part}", max_requests, window_seconds, db=db)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


def rate_limit_dependency(scope: str, max_requests: int = 15, window_seconds: int = 60):
    def _checker(request: Request, db: Session = Depends(get_db)) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return
        client_host = _extract_client_ip(request)
        rate_limiter.check(f"{scope}:{client_host}", max_requests, window_seconds, db=db)

    return _checker
