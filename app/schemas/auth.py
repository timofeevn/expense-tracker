"""Схемы регистрации, токенов и пользователя."""

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.types import Text

LOGIN_RE = re.compile(r"^[A-Za-z0-9_.-]{3,50}$")


class UserCreate(BaseModel):
    first_name: Text = Field(min_length=1, max_length=80)
    last_name: Text = Field(min_length=1, max_length=80)
    login: str
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def check_password_bytes(cls, value: str) -> str:
        """bcrypt принимает не более 72 байт."""
        if len(value.encode()) > 72:
            raise ValueError("Пароль не должен быть длиннее 72 байт")
        return value

    @field_validator("login")
    @classmethod
    def check_login(cls, value: str) -> str:
        """Логин: 3-50 символов, латиница, цифры и _ . -"""
        if not LOGIN_RE.fullmatch(value):
            raise ValueError("Логин: 3-50 символов, латиница, цифры, _ . -")
        return value.lower()


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    login: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class PasswordChange(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def check_password_bytes(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Пароль не должен быть длиннее 72 байт")
        return value
