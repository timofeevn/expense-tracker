"""Хеширование паролей и JWT (access и refresh)."""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import Settings

ACCESS = "access"
REFRESH = "refresh"


def hash_password(password: str) -> str:
    """bcrypt-хеш пароля."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    """Проверка пароля по хешу."""
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


@dataclass
class TokenData:
    """Разобранное содержимое токена."""

    user_id: int
    kind: str
    jti: str
    expires_at: datetime


def create_token(user_id: int, kind: str, settings: Settings) -> tuple[str, TokenData]:
    """Создаёт подписанный токен нужного вида и возвращает его данные."""
    if kind == ACCESS:
        delta = timedelta(minutes=settings.access_token_minutes)
    else:
        delta = timedelta(days=settings.refresh_token_days)
    expires = datetime.now(timezone.utc) + delta
    jti = uuid.uuid4().hex
    payload = {"sub": str(user_id), "type": kind, "jti": jti, "exp": expires}
    token = jwt.encode(payload, settings.secret_key, settings.jwt_algorithm)
    return token, TokenData(user_id, kind, jti, expires)


def decode_token(token: str, kind: str, settings: Settings) -> TokenData | None:
    """Разбирает токен; None, если он испорчен, просрочен или другого вида."""
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.jwt_algorithm]
        )
        if payload.get("type") != kind:
            return None
        expires = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        user_id = int(payload["sub"])
        if not 0 < user_id <= 2_147_483_647:
            return None
        return TokenData(user_id, kind, payload["jti"], expires)
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def jti_hash(jti: str) -> str:
    """Хеш идентификатора refresh-токена для хранения в базе."""
    return hashlib.sha256(jti.encode()).hexdigest()
