from collections import defaultdict
import re
import time
from typing import Any, Dict
from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SCRIPT_TAG_RE = re.compile(r"<\s*/?\s*script[^>]*>", re.IGNORECASE)


def sanitize_text(value: str, max_len: int = 2000) -> str:
    """Strip unsafe control characters and script tags from untrusted user/LLM text."""
    cleaned = CONTROL_CHARS_RE.sub("", value or "")
    cleaned = SCRIPT_TAG_RE.sub("", cleaned)
    return cleaned.strip()[:max_len]


def sanitize_untrusted_dict(data: Dict[str, Any], max_str_len: int = 1500) -> Dict[str, Any]:
    """Recursively sanitize untrusted external API or LLM JSON payloads."""
    out: Dict[str, Any] = {}
    for k, v in data.items():
        safe_key = sanitize_text(str(k), 120)
        if isinstance(v, str):
            out[safe_key] = sanitize_text(v, max_str_len)
        elif isinstance(v, list):
            out[safe_key] = [
                sanitize_untrusted_dict(i, max_str_len)
                if isinstance(i, dict)
                else sanitize_text(i, max_str_len)
                if isinstance(i, str)
                else i
                for i in v[:100]
            ]
        elif isinstance(v, dict):
            out[safe_key] = sanitize_untrusted_dict(v, max_str_len)
        else:
            out[safe_key] = v
    return out


class InMemoryRateLimitMiddleware(BaseHTTPMiddleware):
    """Lightweight sliding-window per-IP rate limiter for API protection."""

    def __init__(self, app, requests_per_minute: int = 180):
        super().__init__(app)
        self.requests_per_minute = max(30, requests_per_minute)
        self.hits: dict[str, list[float]] = defaultdict(list)

    async def dispatch(self, request: Request, call_next):
        if request.url.path in ("/health", "/docs", "/openapi.json"):
            return await call_next(request)
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window_start = now - 60.0
        timestamps = [t for t in self.hits[ip] if t >= window_start]
        if len(timestamps) >= self.requests_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please retry shortly.",
            )
        timestamps.append(now)
        self.hits[ip] = timestamps
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
