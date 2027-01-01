"""Rate limits and the client IP they key on.

Client IP (A5). In production the API runs behind Render's proxy, which appends the address that
connected to it to the right-hand end of X-Forwarded-For. Everything to the left of that entry came
from the client and can be forged, so we count `trusted_proxy_hops` entries from the right and never
read the left-hand side. In development (0 hops) forwarded headers are ignored entirely.
Measured on the live service on 2026-12-19: a direct request with a forged `X-Forwarded-For` was logged
under the forged address by the old `--forwarded-allow-ips='*'` setting.

Note: browser traffic reaches Render through Vercel's /api rewrite, so for those requests the
right-hand entry is a Vercel server shared by many users. Per-IP limits are therefore generous and the
tight limits key on the email or the signed-in user (see docs/HOW_IT_WORKS.md, "Rate limits").

Storage (A7). Every limiter keeps its counters in a cachetools.TTLCache: entries expire after the
window and the cache never holds more than `maxsize` keys, so memory is bounded no matter how many
emails or IPs are tried. Checking a key never creates it. Counters live in this process only; they reset
on a restart, which is acceptable for a single free instance.
"""
from __future__ import annotations

import math
import threading
import time

from cachetools import TTLCache
from fastapi import HTTPException, Request

from .config import get_settings


def now() -> float:
    """Monotonic seconds. A module function so tests can move time forward."""
    return time.monotonic()


_registry: list = []


class SlidingWindow:
    """At most `limit` hits per key within `window` seconds."""

    def __init__(self, window: float, limit=None, maxsize: int = 20_000):
        self.window = window
        self.limit = limit  # int, a callable returning the current limit, or None (pass it per call)
        self._hits: TTLCache = TTLCache(maxsize=maxsize, ttl=window, timer=lambda: now())
        self._lock = threading.Lock()
        _registry.append(self)

    def _limit(self, limit):
        lim = limit if limit is not None else self.limit
        return lim() if callable(lim) else lim

    def _recent(self, key) -> list[float]:
        q = self._hits.get(key)  # .get never inserts
        if not q:
            return []
        t = now()
        return [x for x in q if t - x < self.window]

    def retry_after(self, key, limit=None) -> int:
        """Seconds until the next hit is allowed; 0 if allowed now."""
        with self._lock:
            q = self._recent(key)
            lim = self._limit(limit)
            if len(q) < lim:
                return 0
            return max(1, math.ceil(self.window - (now() - q[len(q) - lim])))

    def hit(self, key) -> None:
        with self._lock:
            q = self._recent(key)
            q.append(now())
            self._hits[key] = q  # re-setting also refreshes the entry's TTL

    def reset(self, key) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()

    def __len__(self) -> int:
        with self._lock:
            self._hits.expire()
            return len(self._hits)


class Backoff:
    """Growing delay per key: the first `free` failures cost nothing, then each further failure doubles
    the wait (1 s, 2 s, 4 s ...) up to `cap` seconds. Nobody is locked out for longer than `cap`."""

    def __init__(self, free, cap, ttl: float, maxsize: int = 20_000):
        self.free, self.cap = free, cap
        self._state: TTLCache = TTLCache(maxsize=maxsize, ttl=ttl, timer=lambda: now())
        self._lock = threading.Lock()
        _registry.append(self)

    def _v(self, x):
        return x() if callable(x) else x

    def retry_after(self, key) -> int:
        with self._lock:
            st = self._state.get(key)
            if not st:
                return 0
            count, last = st
            free = self._v(self.free)
            if count < free:
                return 0
            delay = min(2 ** (count - free), self._v(self.cap))
            wait = delay - (now() - last)
            return math.ceil(wait) if wait > 0 else 0

    def hit(self, key) -> None:
        with self._lock:
            count, _ = self._state.get(key, (0, 0.0))
            self._state[key] = (count + 1, now())

    def reset(self, key) -> None:
        with self._lock:
            self._state.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._state.clear()

    def __len__(self) -> int:
        with self._lock:
            self._state.expire()
            return len(self._state)


def reset_all() -> None:
    for lim in _registry:
        lim.clear()


def size() -> int:
    return sum(len(lim) for lim in _registry)


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    hops = get_settings().proxy_hops
    if hops <= 0:
        return peer
    parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    return parts[-hops] if len(parts) >= hops else peer


def too_many(retry: int, message: str) -> HTTPException:
    return HTTPException(429, message, headers={"Retry-After": str(retry)})


def enforce(limiter: SlidingWindow, key, message: str, limit=None) -> None:
    """Raise 429 if `key` is over its limit, otherwise count this hit."""
    retry = limiter.retry_after(key, limit)
    if retry:
        raise too_many(retry, message)
    limiter.hit(key)


def count_demo_write(user: dict) -> None:
    """Anyone can use the demo account, so what it can create per hour is limited (A2)."""
    if user.get("is_demo"):
        enforce(demo_writes, "demo", "The demo account has reached its limit for this hour. "
                "Sign up for a free account to keep adding expenses.")


def wait_text(seconds: int) -> str:
    return f"{seconds} s" if seconds < 90 else f"{math.ceil(seconds / 60)} min"


# ---------- the limiters ----------

_s = get_settings
# failed sign-ins per (email, IP): blocks one attacker address, not the account (A6)
login_failures = SlidingWindow(window=_s().login_window_seconds, limit=lambda: _s().login_max_attempts)
# failed sign-ins per email from any address: a short, growing delay instead of a lock (A6)
login_backoff = Backoff(free=lambda: _s().login_backoff_free, cap=lambda: _s().login_backoff_cap_seconds,
                        ttl=_s().login_backoff_ttl_seconds)
register_per_ip = SlidingWindow(window=3600, limit=lambda: _s().register_per_ip_per_hour)
scan_per_user = SlidingWindow(window=3600, limit=lambda: _s().scan_per_user_per_hour)
scan_per_ip = SlidingWindow(window=3600, limit=lambda: _s().scan_per_ip_per_hour)
reset_per_email = SlidingWindow(window=3600, limit=lambda: _s().reset_per_email_per_hour)
reset_per_ip = SlidingWindow(window=3600, limit=lambda: _s().reset_per_ip_per_hour)
reset_emails = SlidingWindow(window=86400, limit=lambda: _s().reset_emails_per_day)
demo_writes = SlidingWindow(window=3600, limit=lambda: _s().demo_writes_per_hour)
demo_logins_per_ip = SlidingWindow(window=3600, limit=lambda: 120)
suggest_per_user = SlidingWindow(window=3600, limit=lambda: _s().suggest_per_user_per_hour)
suggest_per_ip = SlidingWindow(window=3600, limit=lambda: _s().suggest_per_ip_per_hour)
