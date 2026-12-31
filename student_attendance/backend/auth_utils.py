"""Pure-Python Django PBKDF2 password verification & stateless lifetime HMAC tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from config import get_auth_secret


def verify_password(plain_password: str, encoded_hash: str) -> bool:
    """Verify Django-compatible pbkdf2_sha256$<iters>$<salt>$<hash> or plain dev hash."""
    if not plain_password or not encoded_hash:
        return False
    if encoded_hash.startswith("pbkdf2_sha256$"):
        try:
            _, iters_s, salt, digest_b64 = encoded_hash.split("$", 3)
            iters = int(iters_s)
            dk = hashlib.pbkdf2_hmac(
                "sha256",
                plain_password.encode("utf-8"),
                salt.encode("utf-8"),
                iters,
            )
            computed = base64.b64encode(dk).decode("ascii").strip()
            return hmac.compare_digest(computed, digest_b64.strip())
        except Exception:
            return False
    return False


def make_pbkdf2_hash(plain_password: str, salt: str = "ies_sa_salt_2026", iterations: int = 260000) -> str:
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    )
    b64 = base64.b64encode(dk).decode("ascii").strip()
    return f"pbkdf2_sha256${iterations}${salt}${b64}"


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64u_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def sign_lifetime_token(user_payload: dict[str, Any]) -> str:
    """Create a stateless lifetime bearer token usable on AWS Lambda and local PC."""
    body = {
        "uid": str(user_payload["id"]),
        "username": user_payload["username"],
        "role": user_payload["role"],
        "iat": int(time.time()),
    }
    raw_b64 = _b64u_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(get_auth_secret().encode("utf-8"), raw_b64.encode("ascii"), hashlib.sha256).digest()
    return f"ies_sa_v1.{raw_b64}.{_b64u_encode(sig)}"


def verify_lifetime_token(token: str) -> dict[str, Any] | None:
    if not token or not token.startswith("ies_sa_v1."):
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    _, raw_b64, sig_b64 = parts
    expected = hmac.new(
        get_auth_secret().encode("utf-8"),
        raw_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    try:
        actual = _b64u_decode(sig_b64)
        if not hmac.compare_digest(expected, actual):
            return None
        return json.loads(_b64u_decode(raw_b64).decode("utf-8"))
    except Exception:
        return None
