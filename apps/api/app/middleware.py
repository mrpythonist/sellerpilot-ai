"""Security middleware: correlation ids, security headers, body limits.

The API uses Bearer tokens, not cookies, so cookie based CSRF does not
apply to API calls. Rate limiting for login is in the auth router, using
an in memory per email counter; it is a first control, and a Redis
backed limiter is the production follow up recorded in
PROJECT_STATUS.md.
"""

import time
import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import ClientDisconnect
from starlette.responses import Response

from .logging_config import correlation_id_var, get_logger

logger = get_logger(__name__)
MAX_BODY_BYTES = 1_000_000
# Multipart uploads carry a file the upload handler caps at 5 MB, so
# the body limit for them allows the file plus multipart overhead.
# Every other content type is capped at MAX_BODY_BYTES.
MAX_MULTIPART_BODY_BYTES = 6_000_000

_TOO_LARGE_BODY = '{"error": {"code": "validation_error", ' '"message": "Request body is too large.", "details": {}}}'


def _body_limit_for(request: Request) -> int:
    content_type = request.headers.get("content-type", "")
    if content_type.startswith("multipart/form-data"):
        return MAX_MULTIPART_BODY_BYTES
    return MAX_BODY_BYTES


def _too_large_response(correlation_id: str) -> Response:
    response = Response(
        content=_TOO_LARGE_BODY,
        status_code=413,
        media_type="application/json",
    )
    response.headers["x-correlation-id"] = correlation_id
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["x-frame-options"] = "DENY"
    response.headers["referrer-policy"] = "no-referrer"
    response.headers["cache-control"] = "no-store"
    return response


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get("x-correlation-id") or uuid.uuid4().hex
        correlation_id_var.set(correlation_id)
        start = time.monotonic()
        limit = _body_limit_for(request)
        length = request.headers.get("content-length")
        if length:
            try:
                if int(length) > limit:
                    return _too_large_response(correlation_id)
            except ValueError:
                # A malformed Content-Length is not a size verdict;
                # the byte count below still enforces the limit.
                pass
        # A chunked body has no Content-Length, so count the bytes as
        # they arrive. Past the limit the downstream app sees a
        # disconnect, so no handler runs on a partial body and no
        # partial upload is stored; the client gets a 413 instead of
        # whatever the handler would have done with truncated input.
        received = 0
        over_limit = False
        original_receive = request._receive

        async def limited_receive():
            nonlocal received, over_limit
            message = await original_receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    over_limit = True
                    return {"type": "http.disconnect"}
            return message

        request._receive = limited_receive
        try:
            response = await call_next(request)
        except ClientDisconnect:
            if over_limit:
                return _too_large_response(correlation_id)
            raise
        if over_limit:
            return _too_large_response(correlation_id)
        response.headers["x-correlation-id"] = correlation_id
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["x-frame-options"] = "DENY"
        response.headers["referrer-policy"] = "no-referrer"
        response.headers["cache-control"] = "no-store"
        duration_ms = int((time.monotonic() - start) * 1000)
        # v1.5: response time header and a slow request log line.
        # Slow means over 500 ms on this single-node VM; the threshold
        # is a local operations signal, not a production SLO.
        response.headers["x-response-time-ms"] = str(duration_ms)
        if duration_ms > 500:
            logger.warning(
                "slow_request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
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
