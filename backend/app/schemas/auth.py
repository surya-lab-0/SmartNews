from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value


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
