from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass


PASSWORD_SCHEME = "pbkdf2_sha256"
PASSWORD_ITERATIONS = 600_000
SESSION_COOKIE_NAME = "ict_session"


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str, *, iterations: int = PASSWORD_ITERATIONS) -> str:
    if len(password) < 12:
        raise ValueError("密码至少需要 12 个字符")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{PASSWORD_SCHEME}:{iterations}:{_b64encode(salt)}:{_b64encode(digest)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations_text, salt_text, expected_text = encoded.split(":", 3)
        if scheme != PASSWORD_SCHEME:
            return False
        iterations = int(iterations_text)
        if iterations < 100_000 or iterations > 2_000_000:
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), _b64decode(salt_text), iterations
        )
        return hmac.compare_digest(actual, _b64decode(expected_text))
    except (TypeError, ValueError):
        return False


@dataclass(frozen=True)
class SessionIdentity:
    username: str
    expires_at: int


def create_session_token(username: str, secret: str, max_age_seconds: int) -> tuple[str, int]:
    expires_at = int(time.time()) + max_age_seconds
    payload = {
        "sub": username,
        "exp": expires_at,
        "nonce": secrets.token_urlsafe(12),
    }
    encoded = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _b64encode(hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest())
    return f"{encoded}.{signature}", expires_at


def verify_session_token(token: str, secret: str, expected_username: str) -> SessionIdentity | None:
    try:
        encoded, signature = token.split(".", 1)
        expected_signature = _b64encode(
            hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(signature, expected_signature):
            return None
        payload = json.loads(_b64decode(encoded))
        username = payload["sub"]
        expires_at = int(payload["exp"])
        if username != expected_username or expires_at <= int(time.time()):
            return None
        return SessionIdentity(username=username, expires_at=expires_at)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None
