from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_verified_subscriber, verify_csrf_token
from app.auth.rate_limiter import enforce_rate_limit, rate_limit_dependency
from app.config import get_settings
from app.database.session import get_db
from app.models.auth import AuthSession
from app.models.subscriber import Subscriber
from app.schemas.auth import MessageResponse
from app.schemas.subscriber import (
    DeleteAccountRequest,
    PreferencesResponse,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    SubscriberProfileResponse,
    UnsubscribeInfoResponse,
    UnsubscribeRequest,
    UpdatePreferencesRequest,
    VerifyEmailRequest,
)
from app.services.subscriber_service import SubscriberService

router = APIRouter(prefix="/subscribers", tags=["Subscribers"])


@router.get("/verify")
def redirect_verify_to_frontend(token: str = Query(..., min_length=1, max_length=512)):
    settings = get_settings()
    target = f"{settings.frontend_url.rstrip('/')}/verify-email?token={quote(token)}"
    return RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("register", max_requests=10, window_seconds=60))],
)
def register_subscriber(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
):
    service = SubscriberService()
    subscriber, selected_categories, email_sent = service.register_subscriber(db, payload)
    note = (
        "A verification link has been sent to your email address."
        if email_sent
        else "Registration saved. SMTP is not currently configured on this server to send the verification email."
    )
    return RegisterResponse(
        message="Registration received. Please verify your email address to activate your Auvyrix subscription.",
        subscriber_id=subscriber.id,
        email=subscriber.email,
        full_name=subscriber.full_name,
        categories=selected_categories,
        delivery_frequency=payload.delivery_frequency,
        verification_email_sent=email_sent,
        verification_note=note,
    )


@router.get("/verify")
def redirect_verify_to_frontend(token: str = Query(..., min_length=1, max_length=512)):
    settings = get_settings()
    target = f"{settings.frontend_url.rstrip('/')}/verify-email?token={quote(token)}"
    return RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)


@router.post(
    "/verify",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("verify", max_requests=20, window_seconds=60))],
)
def verify_subscriber_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
):
    service = SubscriberService()
    subscriber = service.verify_email_token(db, payload.token)
    return MessageResponse(
        message=f"Email verified for {subscriber.email}. You can now sign in to manage your preferences."
    )


@router.get("/verify")
def redirect_verify_to_frontend(token: str = Query(..., min_length=1, max_length=512)):
    settings = get_settings()
    target = f"{settings.frontend_url.rstrip('/')}/verify-email?token={quote(token)}"
    return RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("resend_verify", max_requests=5, window_seconds=60))],
)
def resend_verification(
    payload: ResendVerificationRequest,
    db: Session = Depends(get_db),
):
    SubscriberService().resend_verification_email(db, payload.email)
    return MessageResponse(
        message="If an unverified account exists for this email and SMTP is configured, a fresh verification email has been sent."
    )


@router.get("/profile", response_model=SubscriberProfileResponse)
def get_subscriber_profile(
    subscriber: Subscriber = Depends(get_current_verified_subscriber),
):
    return SubscriberProfileResponse(
        id=subscriber.id,
        full_name=subscriber.full_name,
        email=subscriber.email,
        is_verified=subscriber.is_verified,
        is_active=subscriber.is_active,
        is_admin=subscriber.is_admin,
        created_at=subscriber.created_at,
        updated_at=subscriber.updated_at,
    )


@router.get("/preferences", response_model=PreferencesResponse)
def get_subscriber_preferences(
    subscriber: Subscriber = Depends(get_current_verified_subscriber),
    db: Session = Depends(get_db),
):
    prefs = SubscriberService().get_preferences(db, subscriber)
    return PreferencesResponse(**prefs)


@router.put("/preferences", response_model=PreferencesResponse)
def update_subscriber_preferences(
    payload: UpdatePreferencesRequest,
    session_and_sub: tuple[AuthSession, Subscriber] = Depends(verify_csrf_token),
    db: Session = Depends(get_db),
):
    _, subscriber = session_and_sub
    if not subscriber.is_verified:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before updating preferences.",
        )
    updated = SubscriberService().update_preferences(db, subscriber, payload)
    return PreferencesResponse(**updated)


@router.get("/unsubscribe", response_model=UnsubscribeInfoResponse)
def preview_unsubscribe(
    token: str = Query(..., min_length=10, max_length=512),
    db: Session = Depends(get_db),
):
    info = SubscriberService().inspect_unsubscribe_token(db, token)
    return UnsubscribeInfoResponse(**info)


@router.post("/unsubscribe", response_model=MessageResponse)
def confirm_unsubscribe(
    payload: UnsubscribeRequest,
    db: Session = Depends(get_db),
):
    result = SubscriberService().confirm_unsubscribe(db, payload.token)
    return MessageResponse(message=result["message"])


@router.post(
    "/delete-account",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("delete_account_ip", max_requests=10, window_seconds=300))],
)
def delete_my_account(
    payload: DeleteAccountRequest,
    response: Response,
    session_and_sub: tuple[AuthSession, Subscriber] = Depends(verify_csrf_token),
    db: Session = Depends(get_db),
):
    _, subscriber = session_and_sub
    enforce_rate_limit("delete_account_sub", str(subscriber.id), max_requests=5, window_seconds=300)
    SubscriberService().delete_subscriber_account(
        db,
        subscriber=subscriber,
        password=payload.password,
    )
    settings = get_settings()
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")
    return MessageResponse(
        message="Your account and personal subscriber data have been permanently deleted."
    )
