import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, status

_LOCK = threading.Lock()
_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def enforce_rate_limit(
    *,
    scope: str,
    identifier: str,
    max_requests: int,
    window_seconds: int = 60,
) -> None:
    if max_requests <= 0:
        return

    now = time.monotonic()
    cutoff = now - window_seconds
    bucket_key = f"{scope}:{identifier}"

    with _LOCK:
        bucket = _BUCKETS[bucket_key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= max_requests:
            retry_after = max(1, int(window_seconds - (now - bucket[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {scope}. Please wait {retry_after}s and try again.",
                headers={"Retry-After": str(retry_after)},
            )

        bucket.append(now)
