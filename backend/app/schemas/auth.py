from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.auth.security import check_password_strength


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=512)
    password: str = Field(min_length=8, max_length=128)
    password_confirmation: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, value: str) -> str:
        issue = check_password_strength(value)
        if issue:
            raise ValueError(issue)
        return value

    @model_validator(mode="after")
    def validate_password_match(self):
        if self.password != self.password_confirmation:
            raise ValueError("Password confirmation does not match.")
        return self


class AuthUserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    is_verified: bool
    is_active: bool
    is_admin: bool
    created_at: datetime


class MessageResponse(BaseModel):
    message: str
