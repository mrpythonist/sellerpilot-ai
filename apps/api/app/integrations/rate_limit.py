"""Per store token bucket rate limiting for provider calls.

Each provider has a conservative per minute budget, taken from the
provider's published limits where one is known and set lower where
limits vary by operation (Amazon SP-API limits vary by operation, so
its bucket is small). The bucket is in memory per process; the
persistent record of rate limit events is the integration_logs table,
which diagnostics reads. A rate limit error is never treated as a
data error: the sync stops, records the limit, and retries later.
"""

import time

# Requests per minute, per store, per provider. Conservative defaults.
PROVIDER_LIMITS_PER_MINUTE = {
    "shopify": 40,
    "ebay": 80,
    "amazon": 10,
    "supplier_csv": 1000000,
    "aliexpress": 10,
}


class RateLimitExceeded(Exception):
    def __init__(self, provider: str, retry_after_seconds: float):
        super().__init__(f"Rate limit reached for {provider}.")
        self.provider = provider
        self.retry_after_seconds = retry_after_seconds


class TokenBucket:
    """A token bucket that refills continuously."""

    def __init__(self, capacity: int, refill_per_second: float, now: float | None = None):
        self.capacity = capacity
        self.refill_per_second = refill_per_second
        self.tokens = float(capacity)
        self.updated_at = now if now is not None else time.monotonic()

    def consume(self, amount: int = 1, now: float | None = None) -> bool:
        current = now if now is not None else time.monotonic()
        elapsed = max(0.0, current - self.updated_at)
        self.tokens = min(float(self.capacity), self.tokens + elapsed * self.refill_per_second)
        self.updated_at = current
        if self.tokens < amount:
            return False
        self.tokens -= amount
        return True

    def retry_after_seconds(self, now: float | None = None) -> float:
        current = now if now is not None else time.monotonic()
        elapsed = max(0.0, current - self.updated_at)
        tokens = min(float(self.capacity), self.tokens + elapsed * self.refill_per_second)
        if tokens >= 1:
            return 0.0
        return (1 - tokens) / self.refill_per_second if self.refill_per_second else 60.0


class ProviderRateLimiter:
    """One token bucket per (provider, store id)."""

    def __init__(self):
        self._buckets: dict[tuple[str, str], TokenBucket] = {}

    def _bucket(self, provider: str, store_id: str) -> TokenBucket:
        key = (provider, store_id)
        bucket = self._buckets.get(key)
        if bucket is None:
            per_minute = PROVIDER_LIMITS_PER_MINUTE.get(provider, 10)
            bucket = TokenBucket(capacity=per_minute, refill_per_second=per_minute / 60.0)
            self._buckets[key] = bucket
        return bucket

    def check(self, provider: str, store_id: str) -> None:
        """Consume one token, or raise RateLimitExceeded."""
        bucket = self._bucket(provider, store_id)
        if not bucket.consume():
            raise RateLimitExceeded(provider, bucket.retry_after_seconds())

    def retry_after_seconds(self, provider: str, store_id: str) -> float:
        return self._bucket(provider, store_id).retry_after_seconds()


rate_limiter = ProviderRateLimiter()
