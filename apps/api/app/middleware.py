"""Security middleware: correlation ids, security headers, body limits.

The API uses Bearer tokens, not cookies, so cookie based CSRF does not
apply to API calls. Rate limiting for login is in the auth router, using
an in memory per email and IP counter; it is a first control, and a
Redis backed limiter is the production follow up recorded in
PROJECT_STATUS.md.
"""

import time
import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from .logging_config import correlation_id_var, get_logger

logger = get_logger(__name__)
MAX_BODY_BYTES = 1_000_000


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get("x-correlation-id") or uuid.uuid4().hex
        correlation_id_var.set(correlation_id)
        start = time.monotonic()
        length = request.headers.get("content-length")
        if length and int(length) > MAX_BODY_BYTES:
            body = '{"error": {"code": "validation_error", ' '"message": "Request body is too large.", "details": {}}}'
            return Response(
                content=body,
                status_code=413,
                media_type="application/json",
            )
        response = await call_next(request)
        response.headers["x-correlation-id"] = correlation_id
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["x-frame-options"] = "DENY"
        response.headers["referrer-policy"] = "no-referrer"
        response.headers["cache-control"] = "no-store"
        duration_ms = int((time.monotonic() - start) * 1000)
        logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response
