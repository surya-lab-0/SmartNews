from datetime import datetime
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.auth.security import check_password_strength
from app.database.seed import DEFAULT_CATEGORIES

ALLOWED_FREQUENCIES = ("daily", "weekly", "monthly")
TIME_REGEX = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _validate_category_list(categories: list[str]) -> list[str]:
    if not categories:
        raise ValueError("Please select at least one news category.")
    deduped: list[str] = []
    for item in categories:
        cleaned = item.strip()
        if cleaned not in DEFAULT_CATEGORIES:
            raise ValueError(f"Unsupported news category: {cleaned}")
        if cleaned not in deduped:
            deduped.append(cleaned)
    return deduped


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    password_confirmation: str = Field(min_length=8, max_length=128)
    categories: list[str]
    delivery_frequency: str = "daily"
    consent: bool

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Full name is required.")
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, value: str) -> str:
        issue = check_password_strength(value)
        if issue:
            raise ValueError(issue)
        return value

    @field_validator("categories")
    @classmethod
    def validate_categories(cls, value: list[str]) -> list[str]:
        return _validate_category_list(value)

    @field_validator("delivery_frequency")
    @classmethod
    def validate_frequency(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in ALLOWED_FREQUENCIES:
            raise ValueError("Delivery frequency must be daily, weekly, or monthly.")
        return cleaned

    @field_validator("consent")
    @classmethod
    def validate_consent(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("You must agree to receive personalized news updates.")
        return value

    @model_validator(mode="after")
    def validate_password_match(self):
        if self.password != self.password_confirmation:
            raise ValueError("Password confirmation does not match.")
        return self


class RegisterResponse(BaseModel):
    message: str
    subscriber_id: int
    email: str
    full_name: str
    categories: list[str]
    delivery_frequency: str
    verification_email_sent: bool
    verification_note: str | None = None


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=512)


class ResendVerificationRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value


class SubscriberProfileResponse(BaseModel):
    id: int
    full_name: str
    email: str
    is_verified: bool
    is_active: bool
    is_admin: bool
    created_at: datetime
    updated_at: datetime


class PreferencesResponse(BaseModel):
    full_name: str
    email: str
    is_verified: bool
    is_active: bool
    categories: list[str]
    delivery_frequency: str
    preferred_delivery_time: str
    timezone: str


class UpdatePreferencesRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    categories: list[str]
    delivery_frequency: str
    preferred_delivery_time: str = "06:30"
    timezone: str = "Asia/Kolkata"

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("categories")
    @classmethod
    def validate_categories(cls, value: list[str]) -> list[str]:
        return _validate_category_list(value)

    @field_validator("delivery_frequency")
    @classmethod
    def validate_frequency(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in ALLOWED_FREQUENCIES:
            raise ValueError("Delivery frequency must be daily, weekly, or monthly.")
        return cleaned

    @field_validator("preferred_delivery_time")
    @classmethod
    def validate_time(cls, value: str) -> str:
        cleaned = value.strip()
        if not TIME_REGEX.match(cleaned):
            raise ValueError("Preferred delivery time must use HH:MM (24-hour) format.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        cleaned = value.strip()
        try:
            ZoneInfo(cleaned)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Invalid timezone: {cleaned}") from exc
        return cleaned


class UnsubscribeInfoResponse(BaseModel):
    valid: bool
    already_unsubscribed: bool
    masked_email: str | None = None
    message: str


class UnsubscribeRequest(BaseModel):
    token: str = Field(min_length=10, max_length=512)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm_permanent_deletion: bool

    @field_validator("confirm_permanent_deletion")
    @classmethod
    def validate_confirm(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("Explicit permanent deletion confirmation is required.")
        return value
