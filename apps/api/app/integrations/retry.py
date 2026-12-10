"""Bounded retries with exponential backoff for provider calls.

Transient errors are retried: HTTP 429, HTTP 5xx, and transport
errors (timeouts, connection errors). Permanent errors are not
retried: HTTP 400, 401, 403, 404, and validation errors. A 401 means
the token is bad or expired and is handled by the token refresh path,
not by retrying the same call.
"""

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")

TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}
PERMANENT_STATUS_CODES = {400, 401, 403, 404, 405, 409, 410, 422}


class ProviderError(Exception):
    """An error returned by, or while calling, a provider API."""

    def __init__(self, message: str, status_code: int | None = None, error_code: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code or ("rate_limited" if status_code == 429 else "provider_error")

    @property
    def is_transient(self) -> bool:
        if self.status_code is None:
            return True
        return self.status_code in TRANSIENT_STATUS_CODES

    @property
    def is_permanent(self) -> bool:
        if self.status_code is None:
            return False
        return self.status_code in PERMANENT_STATUS_CODES


def call_with_retry(
    func: Callable[[], T],
    *,
    max_attempts: int = 3,
    base_delay_seconds: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call func, retrying transient ProviderErrors with backoff.

    Delays are base * 2 ** attempt: 1s, 2s, 4s by default. The sleep
    function is injectable so tests can run without waiting.
    """
    last_error: ProviderError | None = None
    for attempt in range(max_attempts):
        try:
            return func()
        except ProviderError as exc:
            last_error = exc
            if not exc.is_transient or attempt == max_attempts - 1:
                raise
            sleep(base_delay_seconds * (2**attempt))
    raise last_error  # pragma: no cover - loop always raises or returns
