from datetime import datetime, timedelta, timezone
import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.auth.security import (
    create_unsubscribe_token,
    generate_token,
    hash_password,
    hash_token,
    verify_password,
    verify_unsubscribe_token,
)
from app.config import get_settings
from app.database.seed import ensure_default_categories
from app.models.auth import AuthSession, EmailVerificationToken, PasswordResetToken
from app.models.logs import EmailDeliveryLog, NewsletterLog, NewsletterSelectionLog
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.schemas.subscriber import RegisterRequest, UpdatePreferencesRequest
from app.services.email_service import EmailService

logger = logging.getLogger(__name__)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        masked_local = local[0] + "*" * max(0, len(local) - 1)
    else:
        masked_local = local[0] + "*" * (len(local) - 2) + local[-1]
    return f"{masked_local}@{domain}"


class SubscriberService:
    def __init__(self, email_service: EmailService | None = None) -> None:
        self.settings = get_settings()
        self.email_service = email_service or EmailService()

    def _issue_verification_token(self, db: Session, subscriber: Subscriber) -> str:
        # Invalidate any previously unused tokens for this subscriber
        now = datetime.now(timezone.utc)
        (
            db.query(EmailVerificationToken)
            .filter(
                EmailVerificationToken.subscriber_id == subscriber.id,
                EmailVerificationToken.used_at.is_(None),
            )
            .update({"used_at": now})
        )

        raw_token = generate_token(32)
        token_record = EmailVerificationToken(
            subscriber_id=subscriber.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(hours=self.settings.verification_token_expire_hours),
        )
        db.add(token_record)
        return raw_token

    def _sync_categories(
        self,
        db: Session,
        subscriber: Subscriber,
        category_names: list[str],
    ) -> list[str]:
        cat_map = ensure_default_categories(db)
        db.query(SubscriberPreference).filter(
            SubscriberPreference.subscriber_id == subscriber.id
        ).delete()

        selected: list[str] = []
        for name in category_names:
            cat = cat_map.get(name)
            if not cat:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unsupported category: {name}",
                )
            db.add(SubscriberPreference(subscriber_id=subscriber.id, category_id=cat.id))
            selected.append(cat.category_name)
        return selected

    def register_subscriber(
        self,
        db: Session,
        payload: RegisterRequest,
    ) -> tuple[Subscriber, list[str], bool]:
        existing = (
            db.query(Subscriber)
            .filter(Subscriber.email == payload.email)
            .first()
        )
        if existing and existing.is_verified:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address is already registered.",
            )

        password_hash = hash_password(payload.password)

        if existing and not existing.is_verified:
            # Safely refresh unverified registration without creating duplicate rows
            subscriber = existing
            subscriber.full_name = payload.full_name
            subscriber.password_hash = password_hash
            subscriber.is_active = True
            subscriber.updated_at = datetime.now(timezone.utc)
        else:
            subscriber = Subscriber(
                full_name=payload.full_name,
                email=payload.email,
                password_hash=password_hash,
                is_verified=False,
                is_active=True,
                is_admin=False,
            )
            db.add(subscriber)
            db.flush()

        selected_categories = self._sync_categories(db, subscriber, payload.categories)

        if subscriber.delivery_setting:
            subscriber.delivery_setting.delivery_frequency = payload.delivery_frequency
        else:
            db.add(
                SubscriberDeliverySetting(
                    subscriber_id=subscriber.id,
                    delivery_frequency=payload.delivery_frequency,
                    preferred_delivery_time="06:30",
                    timezone=self.settings.timezone,
                )
            )

        raw_token = self._issue_verification_token(db, subscriber)
        db.commit()
        db.refresh(subscriber)

        verification_url = (
            f"{self.settings.frontend_url.rstrip('/')}/verify-email?token={raw_token}"
        )
        send_result = self.email_service.send_verification_email(
            to_email=subscriber.email,
            full_name=subscriber.full_name,
            verification_url=verification_url,
            expire_hours=self.settings.verification_token_expire_hours,
        )

        return subscriber, selected_categories, send_result.accepted

    def resend_verification_email(self, db: Session, email: str) -> bool:
        subscriber = (
            db.query(Subscriber)
            .filter(Subscriber.email == email.strip().lower())
            .first()
        )
        if not subscriber or subscriber.is_verified or not subscriber.is_active:
            return False

        raw_token = self._issue_verification_token(db, subscriber)
        db.commit()

        verification_url = (
            f"{self.settings.frontend_url.rstrip('/')}/verify-email?token={raw_token}"
        )
        result = self.email_service.send_verification_email(
            to_email=subscriber.email,
            full_name=subscriber.full_name,
            verification_url=verification_url,
            expire_hours=self.settings.verification_token_expire_hours,
        )
        return result.accepted

    def verify_email_token(self, db: Session, raw_token: str) -> Subscriber:
        token_hash = hash_token(raw_token.strip())
        record = (
            db.query(EmailVerificationToken)
            .filter(EmailVerificationToken.token_hash == token_hash)
            .first()
        )

        if not record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification link is invalid.",
            )

        if record.used_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This verification link has already been used.",
            )

        now = datetime.now(timezone.utc)
        if _as_utc(record.expires_at) <= now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This verification link has expired. Please register again to receive a new link.",
            )

        subscriber = db.get(Subscriber, record.subscriber_id)
        if not subscriber:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Subscriber account not found.",
            )

        record.used_at = now
        subscriber.is_verified = True
        subscriber.is_active = True
        subscriber.updated_at = now
        db.commit()
        db.refresh(subscriber)
        return subscriber

    def authenticate_and_create_session(
        self,
        db: Session,
        *,
        email: str,
        password: str,
        remember_me: bool = False,
    ) -> tuple[Subscriber, str, str, datetime]:
        subscriber = (
            db.query(Subscriber)
            .filter(Subscriber.email == email.strip().lower())
            .first()
        )
        if not subscriber or not verify_password(password, subscriber.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email address or password.",
            )

        if not subscriber.is_verified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Please verify your email address before signing in.",
            )

        if not subscriber.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This subscription is currently inactive or unsubscribed.",
            )

        now = datetime.now(timezone.utc)
        ttl_hours = (
            self.settings.session_expire_hours * 2
            if remember_me
            else self.settings.session_expire_hours
        )
        expires_at = now + timedelta(hours=ttl_hours)

        raw_session_token = generate_token(32)
        raw_csrf_token = generate_token(24)

        auth_session = AuthSession(
            subscriber_id=subscriber.id,
            session_token_hash=hash_token(raw_session_token),
            csrf_token_hash=hash_token(raw_csrf_token),
            expires_at=expires_at,
        )
        db.add(auth_session)
        db.commit()

        return subscriber, raw_session_token, raw_csrf_token, expires_at

    def revoke_session(self, db: Session, auth_session: AuthSession) -> None:
        auth_session.revoked_at = datetime.now(timezone.utc)
        db.commit()

    def get_preferences(self, db: Session, subscriber: Subscriber) -> dict:
        cat_rows = (
            db.query(SubscriberPreference)
            .filter(SubscriberPreference.subscriber_id == subscriber.id)
            .all()
        )
        categories = [row.category.category_name for row in cat_rows if row.category]
        setting = subscriber.delivery_setting
        return {
            "full_name": subscriber.full_name,
            "email": subscriber.email,
            "is_verified": subscriber.is_verified,
            "is_active": subscriber.is_active,
            "categories": categories,
            "delivery_frequency": setting.delivery_frequency if setting else "daily",
            "preferred_delivery_time": setting.preferred_delivery_time if setting else "06:30",
            "timezone": setting.timezone if setting else self.settings.timezone,
        }

    def update_preferences(
        self,
        db: Session,
        subscriber: Subscriber,
        payload: UpdatePreferencesRequest,
    ) -> dict:
        if payload.full_name:
            subscriber.full_name = payload.full_name

        self._sync_categories(db, subscriber, payload.categories)

        if subscriber.delivery_setting:
            subscriber.delivery_setting.delivery_frequency = payload.delivery_frequency
            subscriber.delivery_setting.preferred_delivery_time = payload.preferred_delivery_time
            subscriber.delivery_setting.timezone = payload.timezone
        else:
            db.add(
                SubscriberDeliverySetting(
                    subscriber_id=subscriber.id,
                    delivery_frequency=payload.delivery_frequency,
                    preferred_delivery_time=payload.preferred_delivery_time,
                    timezone=payload.timezone,
                )
            )

        subscriber.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(subscriber)
        return self.get_preferences(db, subscriber)

    def inspect_unsubscribe_token(self, db: Session, token: str) -> dict:
        subscriber_id = verify_unsubscribe_token(token)
        if subscriber_id is None:
            return {
                "valid": False,
                "already_unsubscribed": False,
                "masked_email": None,
                "message": "The unsubscribe link is invalid or corrupted.",
            }
        subscriber = db.get(Subscriber, subscriber_id)
        if not subscriber:
            return {
                "valid": False,
                "already_unsubscribed": False,
                "masked_email": None,
                "message": "Subscriber record was not found.",
            }
        if not subscriber.is_active:
            return {
                "valid": True,
                "already_unsubscribed": True,
                "masked_email": _mask_email(subscriber.email),
                "message": "This email address has already been unsubscribed from Auvyrix.",
            }
        return {
            "valid": True,
            "already_unsubscribed": False,
            "masked_email": _mask_email(subscriber.email),
            "message": "Please confirm that you want to unsubscribe from Auvyrix emails.",
        }

    def confirm_unsubscribe(self, db: Session, token: str) -> dict:
        subscriber_id = verify_unsubscribe_token(token)
        if subscriber_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid unsubscribe token.",
            )
        subscriber = db.get(Subscriber, subscriber_id)
        if not subscriber:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Subscriber not found.",
            )

        now = datetime.now(timezone.utc)
        subscriber.is_active = False
        subscriber.updated_at = now

        # Revoke active sessions cleanly
        (
            db.query(AuthSession)
            .filter(
                AuthSession.subscriber_id == subscriber.id,
                AuthSession.revoked_at.is_(None),
            )
            .update({"revoked_at": now})
        )
        db.commit()

        return {
            "message": "You have been unsubscribed and will no longer receive Auvyrix newsletters.",
            "masked_email": _mask_email(subscriber.email),
        }

    @staticmethod
    def build_unsubscribe_url(subscriber_id: int) -> str:
        settings = get_settings()
        token = create_unsubscribe_token(subscriber_id)
        return f"{settings.frontend_url.rstrip('/')}/unsubscribe?token={token}"

    def request_password_reset(self, db: Session, email: str) -> bool:
        subscriber = (
            db.query(Subscriber)
            .filter(Subscriber.email == email.strip().lower())
            .first()
        )
        if not subscriber or not subscriber.is_verified or not subscriber.is_active:
            return False

        now = datetime.now(timezone.utc)
        (
            db.query(PasswordResetToken)
            .filter(
                PasswordResetToken.subscriber_id == subscriber.id,
                PasswordResetToken.used_at.is_(None),
            )
            .update({"used_at": now})
        )

        raw_token = generate_token(32)
        expire_minutes = max(1, self.settings.password_reset_token_expire_minutes)
        db.add(
            PasswordResetToken(
                subscriber_id=subscriber.id,
                token_hash=hash_token(raw_token),
                expires_at=now + timedelta(minutes=expire_minutes),
            )
        )
        db.commit()

        reset_url = f"{self.settings.frontend_url.rstrip('/')}/reset-password?token={raw_token}"
        send_result = self.email_service.send_password_reset_email(
            to_email=subscriber.email,
            full_name=subscriber.full_name,
            reset_url=reset_url,
            expire_minutes=expire_minutes,
        )
        return send_result.accepted

    def confirm_password_reset(
        self,
        db: Session,
        *,
        raw_token: str,
        new_password: str,
    ) -> Subscriber:
        token_hash = hash_token(raw_token.strip())
        record = (
            db.query(PasswordResetToken)
            .filter(PasswordResetToken.token_hash == token_hash)
            .first()
        )
        if not record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password reset link is invalid.",
            )
        if record.used_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This password reset link has already been used.",
            )

        now = datetime.now(timezone.utc)
        if _as_utc(record.expires_at) <= now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This password reset link has expired. Please request a new one.",
            )

        subscriber = db.get(Subscriber, record.subscriber_id)
        if not subscriber or not subscriber.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Account is inactive or unavailable.",
            )

        record.used_at = now
        subscriber.password_hash = hash_password(new_password)
        subscriber.updated_at = now

        # Invalidate all existing sessions across devices after password reset
        (
            db.query(AuthSession)
            .filter(
                AuthSession.subscriber_id == subscriber.id,
                AuthSession.revoked_at.is_(None),
            )
            .update({"revoked_at": now})
        )
        db.commit()
        db.refresh(subscriber)
        return subscriber

    def delete_subscriber_account(
        self,
        db: Session,
        *,
        subscriber: Subscriber,
        password: str,
    ) -> None:
        if subscriber.is_admin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrator accounts cannot be self-deleted from subscriber preferences.",
            )
        if not verify_password(password, subscriber.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect password. Account deletion cancelled.",
            )

        sub_id = subscriber.id
        # Permanently remove all subscriber-linked logs (including potential SMTP error text), tokens, sessions, and prefs
        db.query(NewsletterSelectionLog).filter(
            NewsletterSelectionLog.subscriber_id == sub_id
        ).delete(synchronize_session=False)
        db.query(EmailDeliveryLog).filter(
            EmailDeliveryLog.subscriber_id == sub_id
        ).delete(synchronize_session=False)
        db.query(NewsletterLog).filter(
            NewsletterLog.subscriber_id == sub_id
        ).delete(synchronize_session=False)
        db.query(EmailVerificationToken).filter(
            EmailVerificationToken.subscriber_id == sub_id
        ).delete(synchronize_session=False)
        db.query(PasswordResetToken).filter(
            PasswordResetToken.subscriber_id == sub_id
        ).delete(synchronize_session=False)
        db.query(AuthSession).filter(
            AuthSession.subscriber_id == sub_id
        ).delete(synchronize_session=False)
        db.query(SubscriberPreference).filter(
            SubscriberPreference.subscriber_id == sub_id
        ).delete(synchronize_session=False)
        db.query(SubscriberDeliverySetting).filter(
            SubscriberDeliverySetting.subscriber_id == sub_id
        ).delete(synchronize_session=False)
        db.query(Subscriber).filter(Subscriber.id == sub_id).delete(
            synchronize_session=False
        )
        db.commit()
