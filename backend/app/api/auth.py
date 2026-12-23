from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_subscriber, verify_csrf_token
from app.auth.rate_limiter import rate_limit_dependency
from app.config import get_settings
from app.database.session import get_db
from app.models.auth import AuthSession
from app.models.subscriber import Subscriber
from app.schemas.auth import AuthUserResponse, LoginRequest, MessageResponse
from app.services.subscriber_service import SubscriberService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_auth_user(subscriber: Subscriber) -> AuthUserResponse:
    return AuthUserResponse(
        id=subscriber.id,
        full_name=subscriber.full_name,
        email=subscriber.email,
        is_verified=subscriber.is_verified,
        is_active=subscriber.is_active,
        is_admin=subscriber.is_admin,
        created_at=subscriber.created_at,
    )


@router.post(
    "/login",
    response_model=AuthUserResponse,
    dependencies=[Depends(rate_limit_dependency("auth_login", max_requests=15, window_seconds=60))],
)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    service = SubscriberService()
    subscriber, raw_session_token, raw_csrf_token, expires_at = (
        service.authenticate_and_create_session(
            db,
            email=payload.email,
            password=payload.password,
            remember_me=payload.remember_me,
        )
    )

    max_age = max(60, int((expires_at - datetime.now(timezone.utc)).total_seconds()))

    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=raw_csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )

    return _to_auth_user(subscriber)


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    session_and_sub: tuple[AuthSession, Subscriber] = Depends(verify_csrf_token),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    auth_session, _ = session_and_sub
    SubscriberService().revoke_session(db, auth_session)

    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")
    return MessageResponse(message="Signed out successfully.")


@router.get("/me", response_model=AuthUserResponse)
def get_me(subscriber: Subscriber = Depends(get_current_subscriber)):
    return _to_auth_user(subscriber)
