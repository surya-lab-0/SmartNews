from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Subscriber(Base):
    __tablename__ = "subscribers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    preferences: Mapped[list["SubscriberPreference"]] = relationship(
        back_populates="subscriber", cascade="all, delete-orphan"
    )
    delivery_setting: Mapped["SubscriberDeliverySetting | None"] = relationship(
        back_populates="subscriber", cascade="all, delete-orphan", uselist=False
    )
    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="subscriber", cascade="all, delete-orphan"
    )
    verification_tokens: Mapped[list["EmailVerificationToken"]] = relationship(
        back_populates="subscriber", cascade="all, delete-orphan"
    )
    password_reset_tokens: Mapped[list["PasswordResetToken"]] = relationship(
        back_populates="subscriber", cascade="all, delete-orphan"
    )
    email_delivery_logs: Mapped[list["EmailDeliveryLog"]] = relationship(
        back_populates="subscriber", cascade="all, delete-orphan"
    )
    newsletter_logs: Mapped[list["NewsletterLog"]] = relationship(
        back_populates="subscriber", cascade="all, delete-orphan"
    )


class SubscriberPreference(Base):
    __tablename__ = "subscriber_preferences"
    __table_args__ = (
        UniqueConstraint("subscriber_id", "category_id", name="uq_subscriber_category"),
        Index("ix_subscriber_preferences_subscriber_id", "subscriber_id"),
        Index("ix_subscriber_preferences_category_id", "category_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscriber_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="CASCADE"), nullable=False
    )

    subscriber: Mapped["Subscriber"] = relationship(back_populates="preferences")
    category: Mapped["Category"] = relationship(back_populates="subscriber_preferences")


class SubscriberDeliverySetting(Base):
    __tablename__ = "subscriber_delivery_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscriber_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    delivery_frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="daily")
    preferred_delivery_time: Mapped[str] = mapped_column(String(10), nullable=False, default="06:30")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")

    subscriber: Mapped["Subscriber"] = relationship(back_populates="delivery_setting")
