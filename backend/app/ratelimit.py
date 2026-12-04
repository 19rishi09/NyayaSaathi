"""Tiny in-memory limiter against password guessing (per IP + email).
Good enough for one server process. For several servers, use a shared store such as Redis."""
import time
from collections import defaultdict, deque

from fastapi import HTTPException, status

from app import config

MAX_FAILURES = 8
WINDOW_SECONDS = 10 * 60

_failures: dict[str, deque] = defaultdict(deque)


def _recent(key: str) -> deque:
    q = _failures[key]
    cutoff = time.monotonic() - WINDOW_SECONDS
    while q and q[0] < cutoff:
        q.popleft()
    if not q:
        _failures.pop(key, None)
    return q


def check_login_allowed(ip: str, email: str) -> None:
    q = _recent(f"{ip}|{email.lower()}")
    if len(q) >= MAX_FAILURES:
        retry = int(WINDOW_SECONDS - (time.monotonic() - q[0])) + 1
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed login attempts. Please wait a few minutes and try again.",
            headers={"Retry-After": str(retry)},
        )


def record_failure(ip: str, email: str) -> None:
    _failures[f"{ip}|{email.lower()}"].append(time.monotonic())


def clear_failures(ip: str, email: str) -> None:
    _failures.pop(f"{ip}|{email.lower()}", None)


# ---------- limit on calls that use the AI (per user, per hour) ----------
AI_WINDOW_SECONDS = 60 * 60
_ai_calls: dict[int, deque] = defaultdict(deque)


def check_ai_allowed(user_id: int) -> None:
    """Counts one AI-using request for this user, or raises 429 if they used up the hour.
    AI_RATE_LIMIT_PER_HOUR=0 switches the limit off."""
    limit = config.AI_RATE_LIMIT_PER_HOUR
    if limit <= 0:
        return
    q = _ai_calls[user_id]
    cutoff = time.monotonic() - AI_WINDOW_SECONDS
    while q and q[0] < cutoff:
        q.popleft()
    if len(q) >= limit:
        retry = int(AI_WINDOW_SECONDS - (time.monotonic() - q[0])) + 1
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "You have used the AI many times in the last hour. Please try again a little later.",
            headers={"Retry-After": str(retry)},
        )
    q.append(time.monotonic())


def reset_ai_limits() -> None:
    _ai_calls.clear()
