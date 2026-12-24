import base64
import hashlib
import hmac
import re
import secrets

from app.config import get_settings

_password_hasher = None


def _get_password_hasher():
    global _password_hasher
    if _password_hasher is None:
        from argon2 import PasswordHasher

        _password_hasher = PasswordHasher()
    return _password_hasher


def hash_password(password: str) -> str:
    return _get_password_hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    from argon2.exceptions import InvalidHashError, VerifyMismatchError

    try:
        return _get_password_hasher().verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def check_password_strength(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password must be 128 characters or fewer."
    if not re.search(r"[A-Z]", password):
        return "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must contain at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must contain at least one number."
    return None


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _sign_payload(payload: str) -> str:
    secret = get_settings().secret_key.encode("utf-8")
    sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")


def create_unsubscribe_token(subscriber_id: int) -> str:
    nonce = secrets.token_urlsafe(12)
    raw = f"unsub:{subscriber_id}:{nonce}"
    encoded = base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")
    signature = _sign_payload(encoded)
    return f"{encoded}.{signature}"


def verify_unsubscribe_token(token: str) -> int | None:
    if not token or "." not in token:
        return None
    try:
        encoded, provided_sig = token.split(".", 1)
        expected_sig = _sign_payload(encoded)
        if not hmac.compare_digest(provided_sig, expected_sig):
            return None
        padded = encoded + "=" * (-len(encoded) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        prefix, sub_id_str, _nonce = decoded.split(":", 2)
        if prefix != "unsub":
            return None
        return int(sub_id_str)
    except Exception:
        return None
