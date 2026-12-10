"""Token encryption: AES-256-GCM with a key from the environment.

The key comes from TOKEN_ENCRYPTION_KEY and must be 32 bytes,
base64 encoded. The placeholder in .env.example is not a valid key,
so encryption raises a clear error until a real key is configured.
Encrypted values are base64 of nonce + ciphertext + tag. Plaintext
tokens are never logged and never returned in API responses.
"""

import base64
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..config import settings


def _load_key() -> bytes:
    raw = (settings.token_encryption_key or "").strip()
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception:
        raise ValueError(
            "TOKEN_ENCRYPTION_KEY is not valid base64. Set it to 32 random bytes, base64 encoded."
        ) from None
    if len(key) != 32:
        raise ValueError(
            "TOKEN_ENCRYPTION_KEY must decode to 32 bytes for AES-256-GCM. "
            'Generate one with: python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"'
        )
    return key


def encrypt_token(plaintext: str) -> str:
    """Encrypt one token value. Returns base64(nonce + ciphertext)."""
    key = _load_key()
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    return base64.b64encode(nonce + ciphertext).decode("ascii")


def decrypt_token(value: str) -> str:
    """Decrypt a value produced by encrypt_token."""
    key = _load_key()
    try:
        raw = base64.b64decode(value, validate=True)
    except Exception:
        raise ValueError("Stored token value is not valid base64.") from None
    if len(raw) < 13:
        raise ValueError("Stored token value is too short to be an encrypted token.")
    nonce, ciphertext = raw[:12], raw[12:]
    return AESGCM(key).decrypt(nonce, ciphertext, None).decode("utf-8")


def generate_token_encryption_key() -> str:
    """Generate a new base64 32 byte key. Used by tests and setup only."""
    return base64.b64encode(os.urandom(32)).decode("ascii")
