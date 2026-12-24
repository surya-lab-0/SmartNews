from datetime import datetime, timezone
import hmac
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.security import hash_token
from app.config import get_settings
from app.database.session import get_db
from app.models.auth import AuthSession
from app.models.subscriber import Subscriber


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_current_session_and_subscriber(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[AuthSession, Subscriber]:
    settings = get_settings()
    raw_session_token = request.cookies.get(settings.session_cookie_name)
    if not raw_session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    token_hash = hash_token(raw_session_token)
    auth_session = (
        db.query(AuthSession)
        .filter(AuthSession.session_token_hash == token_hash)
        .first()
    )

    now = datetime.now(timezone.utc)
    if (
        not auth_session
        or auth_session.revoked_at is not None
        or _as_utc(auth_session.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired or is invalid. Please sign in again.",
        )

    subscriber = db.get(Subscriber, auth_session.subscriber_id)
    if not subscriber or not subscriber.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or unavailable.",
        )

    return auth_session, subscriber


def verify_csrf_token(
    request: Request,
    session_and_sub: tuple[AuthSession, Subscriber] = Depends(get_current_session_and_subscriber),
) -> tuple[AuthSession, Subscriber]:
    auth_session, subscriber = session_and_sub
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return auth_session, subscriber

    settings = get_settings()
    origin_hdr = request.headers.get("Origin") or request.headers.get("Referer")
    if origin_hdr:
        parsed_req = urlparse(origin_hdr)
        req_origin = f"{parsed_req.scheme}://{parsed_req.netloc}".lower() if parsed_req.netloc else ""
        allowed = {o.rstrip("/").lower() for o in settings.cors_origins()}
        host_hdr = (request.headers.get("Host") or "").strip().lower()
        if req_origin and req_origin not in allowed and parsed_req.netloc.lower() != host_hdr:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-origin request rejected.",
            )

    header_token = request.headers.get("X-CSRF-Token")
    cookie_token = request.cookies.get(settings.csrf_cookie_name)

    if not header_token or not cookie_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing CSRF validation token.",
        )

    if not hmac.compare_digest(header_token, cookie_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid CSRF token.",
        )

    if not hmac.compare_digest(hash_token(header_token), auth_session.csrf_token_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token mismatch.",
        )

    return auth_session, subscriber


def get_current_subscriber(
    session_and_sub: tuple[AuthSession, Subscriber] = Depends(get_current_session_and_subscriber),
) -> Subscriber:
    return session_and_sub[1]


def get_current_verified_subscriber(
    subscriber: Subscriber = Depends(get_current_subscriber),
) -> Subscriber:
    if not subscriber.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before managing preferences.",
        )
    return subscriber


def get_current_admin(
    subscriber: Subscriber = Depends(get_current_subscriber),
) -> Subscriber:
    if not subscriber.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return subscriber


def get_current_admin_csrf(
    session_and_sub: tuple[AuthSession, Subscriber] = Depends(verify_csrf_token),
) -> Subscriber:
    subscriber = session_and_sub[1]
    if not subscriber.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return subscriber


def get_current_admin_session_csrf(
    session_and_sub: tuple[AuthSession, Subscriber] = Depends(verify_csrf_token),
) -> tuple[AuthSession, Subscriber]:
    auth_session, subscriber = session_and_sub
    if not subscriber.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return auth_session, subscriber
