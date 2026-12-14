"""Request/response logging middleware with request correlation IDs."""

from __future__ import annotations

import logging
import time
import uuid

logger = logging.getLogger("civicmind.requests")
SLOW_REQUEST_MS = 1500


class RequestLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = request.META.get("HTTP_X_REQUEST_ID") or uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = self.get_response(request)
        duration_ms = (time.perf_counter() - started) * 1000
        response["X-Request-ID"] = request.request_id
        if request.path.startswith("/api/"):
            level = logging.WARNING if duration_ms > SLOW_REQUEST_MS else logging.INFO
            logger.log(
                level,
                "%s %s -> %s in %.0fms rid=%s",
                request.method,
                request.path,
                response.status_code,
                duration_ms,
                request.request_id,
            )
        return response
