"""
Request Context Middleware

This module provides middleware for adding request IDs and context to all requests.
"""

import uuid
from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from utils.logging_config import get_logger

logger = get_logger(__name__)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Middleware to add request ID and context to all requests."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request and add context."""
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        logger.debug(
            f"Request started: {request.method} {request.url.path}",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "client": request.client.host if request.client else None,
            },
        )

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id

        logger.debug(
            f"Request completed: {request.method} {request.url.path} - {response.status_code}",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
            },
        )

        return response
