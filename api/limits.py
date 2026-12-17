"""Request limits, so one visitor cannot use up the server or the Groq quota.

Two layers:
  general   every /assess and /explain call, per visitor        -> 429 when over
  ai        calls that would use the AI service, per visitor + overall
                                                                -> the engine's own text is used instead

Counts live in memory. That is enough for one container; several containers would each keep their own.

Settings (environment, all optional):
  RATE_LIMIT_PER_MINUTE   default 30    general limit per visitor
  AI_PER_VISITOR          default 5     AI explanations per visitor ...
  AI_WINDOW_MINUTES       default 10    ... in this many minutes
  AI_PER_MINUTE_TOTAL     default 3     AI explanations per minute, all visitors together
  TRUSTED_PROXY_HOPS      default 0     how many proxies sit in front (see client_ip)
"""

import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

from fastapi import Request


class SlidingWindow:
    """Allow at most `limit` events per `window` seconds for each key."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self.events: dict[str, deque] = {}
        self.lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        with self.lock:
            if len(self.events) > 10_000:  # forget visitors who have gone quiet
                self.events = {k: q for k, q in self.events.items() if q and now - q[-1] < self.window}
            queue = self.events.setdefault(key, deque())
            while queue and now - queue[0] >= self.window:
                queue.popleft()
            if len(queue) >= self.limit:
                return False
            queue.append(now)
            return True

    def retry_after(self, key: str) -> int:
        """Whole seconds until this key may try again."""
        now = self.clock()
        with self.lock:
            queue = self.events.get(key)
            if not queue:
                return 1
            return max(1, int(queue[0] + self.window - now) + 1)


def client_ip(request: Request, proxy_hops: int) -> str:
    """Who is calling.

    Behind a host's proxy, every request seems to come from the proxy, so we read X-Forwarded-For.
    Each proxy appends the address it saw, so only the entries added by OUR proxies can be trusted.
    With proxy_hops=1 we take the last entry. Anything the caller put earlier in the header is ignored.
    With proxy_hops=0 (the default) the header is never trusted, so it cannot be faked.
    """
    if proxy_hops > 0:
        parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(parts) >= proxy_hops:
            return parts[-proxy_hops]
    return request.client.host if request.client else "unknown"


@dataclass
class Limits:
    general: SlidingWindow
    ai_visitor: SlidingWindow
    ai_total: SlidingWindow
    proxy_hops: int = 0

    @classmethod
    def from_env(cls, clock: Callable[[], float] = time.monotonic) -> "Limits":
        def number(name: str, default: int) -> int:
            try:
                return max(0, int(os.environ.get(name, default)))
            except ValueError:
                return default

        return cls(
            general=SlidingWindow(number("RATE_LIMIT_PER_MINUTE", 30), 60, clock),
            ai_visitor=SlidingWindow(number("AI_PER_VISITOR", 5), number("AI_WINDOW_MINUTES", 10) * 60, clock),
            ai_total=SlidingWindow(number("AI_PER_MINUTE_TOTAL", 3), 60, clock),
            proxy_hops=number("TRUSTED_PROXY_HOPS", 0),
        )

    def ai_allowed(self, visitor: str) -> bool:
        return self.ai_visitor.allow(visitor) and self.ai_total.allow("all")
