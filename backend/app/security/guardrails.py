import re
import time
from collections import defaultdict
from typing import Any, Dict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SCRIPT_TAG_RE = re.compile(r"<\s*/?\s*(script|iframe|object|embed)[^>]*>", re.IGNORECASE)
JS_URI_RE = re.compile(r"javascript\s*:", re.IGNORECASE)
EVENT_HANDLER_RE = re.compile(r"\bon[a-z]+\s*=", re.IGNORECASE)
MAX_BODY_BYTES = 1_048_576  # 1 MiB payload cap


def sanitize_text(value: str, max_len: int = 2000) -> str:
    """Strip unsafe control characters, script/iframe tags, JS URIs, and inline event handlers."""
    cleaned = CONTROL_CHARS_RE.sub("", value or "")
    cleaned = SCRIPT_TAG_RE.sub("", cleaned)
    cleaned = JS_URI_RE.sub("", cleaned)
    cleaned = EVENT_HANDLER_RE.sub("", cleaned)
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
    """Bounded sliding-window per-IP rate limiter, payload guard, and security headers middleware."""

    def __init__(self, app, requests_per_minute: int = 180):
        super().__init__(app)
        self.requests_per_minute = max(10, requests_per_minute)
        self.hits: dict[str, list[float]] = defaultdict(list)

    def _apply_security_headers(self, response) -> None:
        settings = get_settings()
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["X-XSS-Protection"] = "0"
        if settings.APP_ENV == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > MAX_BODY_BYTES:
            return JSONResponse(status_code=413, content={"detail": "Request payload exceeds 1 MiB safety limit."})

        if request.url.path not in ("/health", "/docs", "/openapi.json"):
            ip = request.client.host if request.client else "unknown"
            now = time.monotonic()
            window_start = now - 60.0
            if len(self.hits) > 5000:
                self.hits = defaultdict(
                    list,
                    {k: [t for t in ts if t >= window_start] for k, ts in self.hits.items() if ts and ts[-1] >= window_start},
                )
            timestamps = [t for t in self.hits[ip] if t >= window_start]
            if len(timestamps) >= self.requests_per_minute:
                resp = JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Please retry shortly."})
                self._apply_security_headers(resp)
                return resp
            timestamps.append(now)
            self.hits[ip] = timestamps

        response = await call_next(request)
        self._apply_security_headers(response)
        return response
