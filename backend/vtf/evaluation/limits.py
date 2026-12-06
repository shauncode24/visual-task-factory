"""Retry manager and per-provider rate limiting (spec §5.4.1)."""

from __future__ import annotations

import asyncio
import os
import time
from collections import deque
from collections.abc import Awaitable, Callable

from vtf.evaluation.adapters import RawResult

MAX_ATTEMPTS = 4
BASE_DELAY_S = 2.0
MAX_DELAY_S = 60.0

# requests per minute, concurrent requests. Override with VTF_RPM_<PROVIDER>.
DEFAULT_LIMITS: dict[str, tuple[float, int]] = {
    "gemini": (10, 2),
    "groq": (4, 1),  # the free tier allows 8000 tokens per minute
    "openrouter": (10, 1),
    "nvidia": (20, 2),  # limits are not published; override with VTF_RPM_NVIDIA
    "ollama": (600, 1),  # local; one request at a time
}

Sleep = Callable[[float], Awaitable[None]]


async def call_with_retry(
    call: Callable[[], Awaitable[RawResult]],
    *,
    max_attempts: int = MAX_ATTEMPTS,
    sleep: Sleep = asyncio.sleep,
) -> tuple[RawResult, int]:
    """Retry 429, 5xx and network failures with exponential backoff.

    Returns the last result and the number of attempts made.
    """
    result = await call()
    attempts = 1
    while result.retryable and attempts < max_attempts:
        delay = min(max(result.retry_after or 0.0, BASE_DELAY_S * 2 ** (attempts - 1)), MAX_DELAY_S)
        await sleep(delay)
        result = await call()
        attempts += 1
    return result, attempts


class RateLimiter:
    """At most `per_minute` starts in any 60 s window and `concurrency` in flight."""

    def __init__(
        self,
        per_minute: float,
        concurrency: int = 1,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self.per_minute = per_minute
        self.clock = clock
        self.sleep = sleep
        self.started: deque[float] = deque()
        self.semaphore = asyncio.Semaphore(concurrency)
        self.lock = asyncio.Lock()

    async def __aenter__(self) -> RateLimiter:
        await self.semaphore.acquire()
        async with self.lock:
            while True:
                now = self.clock()
                while self.started and now - self.started[0] >= 60:
                    self.started.popleft()
                if len(self.started) < self.per_minute:
                    self.started.append(now)
                    return self
                await self.sleep(60 - (now - self.started[0]))

    async def __aexit__(self, *exc: object) -> None:
        self.semaphore.release()


def limits_for(provider: str) -> tuple[float, int]:
    per_minute, concurrency = DEFAULT_LIMITS[provider]
    override = os.getenv(f"VTF_RPM_{provider.upper()}")
    return (float(override) if override else per_minute), concurrency
