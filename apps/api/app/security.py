"""Authentication primitives.

Passwords are hashed with Argon2id. Plain passwords are never stored or
logged. Access tokens are short lived JWTs (15 minutes). Refresh tokens
rotate on every use, are stored hashed (SHA-256 of the token value), and
can be revoked. Email verification and password reset tokens are random
values stored hashed, single use, and time limited.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from .config import settings

_password_hasher = PasswordHasher()

# A small list of common passwords that are rejected at registration and
# at password reset. This is a first check, not a full breach database.
COMMON_PASSWORDS = {
    "password",
    "password123",
    "password1234",
    "123456",
    "12345678",
    "123456789",
    "1234567890",
    "qwerty",
    "qwerty123",
    "letmein",
    "admin",
    "admin123",
    "welcome",
    "welcome123",
    "changeme",
    "sellerpilot",
    "password1",
    "1234567",
    "12345678910",
    "iloveyou",
    "monkey",
    "dragon",
    "football",
    "sunshine",
    "master",
    "superman",
    "michael",
    "shadow",
    "killer",
    "trustno1",
}


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def password_is_acceptable(password: str) -> str | None:
    """Return an error message when the password is not acceptable, else None."""
    if len(password) < 12:
        return "Password must be at least 12 characters long."
    if password.lower() in COMMON_PASSWORDS:
        return "Password is too common. Choose a less common password."
    return None


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def create_access_token(user_id: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "access":
        return None
    return payload
