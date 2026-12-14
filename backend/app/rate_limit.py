"""Simple in-memory IP-based rate limiter with stale-entry eviction and proxy IP support."""

import time
from collections.abc import Callable
from threading import Lock

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


def get_client_ip(request: Request) -> str:
    """提取客户端真实 IP（兼容 Nginx 等反向代理）。"""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_ip = forwarded_for.split(",")[0].strip()
        if first_ip:
            return first_ip
    real_ip = request.headers.get("x-real-ip")
    if real_ip and real_ip.strip():
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Track per-IP request timestamps with a sliding window and automatic cleanup."""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._store: dict[str, list[float]] = {}
        self._lock = Lock()
        self._calls_since_sweep = 0

    def _prune_ip(self, ip: str, cutoff: float) -> list[float]:
        timestamps = self._store.get(ip)
        if not timestamps:
            return []
        active = [t for t in timestamps if t > cutoff]
        if active:
            self._store[ip] = active
        else:
            self._store.pop(ip, None)
        return active

    def _sweep_stale(self, cutoff: float) -> None:
        stale_ips = [
            ip for ip, timestamps in self._store.items()
            if not any(t > cutoff for t in timestamps)
        ]
        for ip in stale_ips:
            self._store.pop(ip, None)

    def is_allowed(self, ip: str) -> bool:
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            self._calls_since_sweep += 1
            if self._calls_since_sweep >= 256:
                self._sweep_stale(cutoff)
                self._calls_since_sweep = 0

            active = self._prune_ip(ip, cutoff)
            if len(active) >= self._max:
                return False
            active.append(now)
            self._store[ip] = active
            return True


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self, app, limiter: RateLimiter, skip_paths: set[str] | None = None
    ) -> None:
        super().__init__(app)
        self._limiter = limiter
        self._skip = skip_paths or {"/health", "/"}

    async def dispatch(self, request: Request, call_next: Callable):
        if request.url.path in self._skip:
            return await call_next(request)

        ip = get_client_ip(request)
        if not self._limiter.is_allowed(ip):
            return JSONResponse(
                status_code=429,
                content={"detail": "请求过于频繁，请稍后重试。"},
            )
        return await call_next(request)
