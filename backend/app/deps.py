"""Shared dependencies: who is the logged-in user?"""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app import ratelimit
from app.database import get_db
from app.models import User
from app.security import password_fingerprint, read_access_token

# tokenUrl powers the "Authorize" button in /docs
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = read_access_token(token)
    if payload is None:
        raise credentials_error
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise credentials_error
    # A token made before the last password change no longer works
    if payload.get("pwf") != password_fingerprint(user.password_hash):
        raise credentials_error
    return user


def ai_rate_limit(user: User = Depends(get_current_user)) -> User:
    """Use instead of get_current_user on routes that call the AI: it also enforces the hourly limit."""
    ratelimit.check_ai_allowed(user.id)
    return user
