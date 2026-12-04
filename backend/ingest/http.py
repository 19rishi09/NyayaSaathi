"""Tiny JSON-over-HTTP helper with retry and back-off (standard library only)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Callable, Optional


class HttpError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


def post_json(
    url: str,
    payload: dict,
    headers: Optional[dict] = None,
    *,
    timeout: float = 120,
    retries: int = 5,
    opener: Callable = urllib.request.urlopen,
    sleep: Callable[[float], None] = time.sleep,
    on_retry: Optional[Callable[[int, int, float], None]] = None,
) -> dict:
    """POSTs JSON and returns the JSON answer. Waits and retries when the server says "too many requests" (429)
    or has a temporary problem (5xx), using the Retry-After header when given, otherwise 2, 4, 8... seconds."""
    data = json.dumps(payload).encode("utf-8")
    request_headers = {"Content-Type": "application/json", **(headers or {})}
    last: Optional[HttpError] = None
    for attempt in range(retries + 1):
        request = urllib.request.Request(url, data=data, headers=request_headers, method="POST")
        try:
            with opener(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")[:500]
            except Exception:  # noqa: BLE001
                pass
            last = HttpError(exc.code, body or exc.reason)
            if exc.code != 429 and not 500 <= exc.code < 600:
                raise last from None  # a real mistake (bad key, bad request): retrying will not help
            wait = 0.0
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            if retry_after and retry_after.replace(".", "", 1).isdigit():
                wait = float(retry_after)
            wait = min(max(wait, 2.0**attempt), 60.0)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = HttpError(0, f"network problem: {exc}")
            wait = min(2.0**attempt, 60.0)
        if attempt < retries:
            if on_retry:
                on_retry(attempt + 1, retries, wait)
            sleep(wait)
    assert last is not None
    raise last
