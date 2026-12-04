"""Password hashing and login tokens (JWT)."""
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt

from app import config


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


# Used so a wrong email takes about as long as a wrong password (hides which emails exist)
DUMMY_HASH = hash_password("not-a-real-password")


def password_fingerprint(password_hash: str) -> str:
    """A short fingerprint of the current password hash. It is stored inside every login token,
    so changing the password instantly invalidates all older tokens (other devices are signed out)
    without needing any extra database column."""
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:16]


def create_access_token(user_id: int, password_hash: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "pwf": password_fingerprint(password_hash),
        "iat": now,
        "exp": now + timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, config.SECRET_KEY, algorithm=config.JWT_ALGORITHM)


def read_access_token(token: str) -> Optional[dict]:
    """Returns the token's contents if it is genuine and not expired, otherwise None."""
    try:
        payload = jwt.decode(
            token,
            config.SECRET_KEY,
            algorithms=[config.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        int(payload["sub"])
        return payload
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def decode_access_token(token: str) -> Optional[int]:
    payload = read_access_token(token)
    return int(payload["sub"]) if payload else None
