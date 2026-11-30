"""Password and token helpers. No default password; first-run setup requires localhost."""
import re
import secrets
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError

HASHER = PasswordHasher()


def hash_password(value: str) -> str:
    if len(value) < 12 or len(value) > 200:
        raise ValueError("A senha deve ter entre 12 e 200 caracteres")
    return HASHER.hash(value)


def verify_password(value: str, encoded: str) -> bool:
    try:
        return HASHER.verify(encoded, value)
    except (VerifyMismatchError, VerificationError):
        return False


def is_username_valid(value: str) -> bool:
    return bool(re.fullmatch(r"[a-zA-Z0-9_.-]{3,40}", value))


def new_token() -> str:
    return secrets.token_urlsafe(32)


def secure_compare(a: str, b: str) -> bool:
    return secrets.compare_digest(a, b)
