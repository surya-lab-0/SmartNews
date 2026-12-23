from collections import defaultdict, deque
import time
from fastapi import HTTPException, Request, status

from app.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        self._hits.clear()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a moment and try again.",
            )
        bucket.append(now)


rate_limiter = SlidingWindowRateLimiter()


def rate_limit_dependency(scope: str, max_requests: int = 15, window_seconds: int = 60):
    def _checker(request: Request) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return
        client_host = request.client.host if request.client else "unknown"
        rate_limiter.check(f"{scope}:{client_host}", max_requests, window_seconds)

    return _checker
