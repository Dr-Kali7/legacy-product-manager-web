"""
Global Error Handlers

This module provides global exception handlers for FastAPI to ensure
consistent error responses across the application.
"""

import uuid

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from models.responses import ErrorResponse, ValidationErrorResponse
from utils.exceptions import ProductManagerException
from utils.logging_config import get_logger

logger = get_logger(__name__)


def get_request_id(request: Request) -> str:
    """Extract or generate request ID from request."""
    request_id = getattr(request.state, "request_id", None)
    if not request_id:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
    return request_id


async def product_manager_exception_handler(
    request: Request, exc: ProductManagerException
) -> JSONResponse:
    """
    Handle ProductManagerException and convert to HTTP response.

    Args:
        request: FastAPI request object
        exc: The exception that was raised

    Returns:
        JSONResponse with error details
    """
    request_id = get_request_id(request)

    logger.error(
        f"ProductManagerException: {exc.message}",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "method": request.method,
            "status_code": exc.status_code,
            "details": exc.details,
        },
        exc_info=True,
    )

    from config.settings import settings

    error_response = ErrorResponse(
        success=False,
        error=exc.message,
        request_id=request_id,
        details=exc.details if settings.ENVIRONMENT != "production" else None,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=error_response.model_dump(exclude_none=True),
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """
    Handle HTTPException and format consistently.

    Args:
        request: FastAPI request object
        exc: The HTTPException that was raised

    Returns:
        JSONResponse with error details
    """
    request_id = get_request_id(request)

    logger.warning(
        f"HTTPException: {exc.detail}",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "method": request.method,
            "status_code": exc.status_code,
        },
    )

    error_response = ErrorResponse(
        success=False,
        error=exc.detail,
        request_id=request_id,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=error_response.model_dump(exclude_none=True),
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """
    Handle Pydantic validation errors.

    Args:
        request: FastAPI request object
        exc: The validation error

    Returns:
        JSONResponse with validation error details
    """
    request_id = get_request_id(request)

    errors = []
    for error in exc.errors():
        field = ".".join(str(loc) for loc in error.get("loc", []))
        errors.append(
            {
                "field": field,
                "message": error.get("msg"),
                "type": error.get("type"),
            }
        )

    logger.warning(
        f"Validation error: {len(errors)} field(s) failed validation",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "method": request.method,
            "errors": errors,
        },
    )

    validation_response = ValidationErrorResponse(
        success=False,
        error="Validation failed",
        request_id=request_id,
        validation_errors=errors,
    )

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=validation_response.model_dump(exclude_none=True),
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Handle unexpected exceptions.

    Args:
        request: FastAPI request object
        exc: The unexpected exception

    Returns:
        JSONResponse with generic error message
    """
    request_id = get_request_id(request)

    logger.error(
        f"Unexpected exception: {type(exc).__name__}: {str(exc)}",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "method": request.method,
            "exception_type": type(exc).__name__,
        },
        exc_info=True,
    )

    from config.settings import settings

    if settings.ENVIRONMENT == "production":
        error_message = "An internal server error occurred. Please try again later."
    else:
        error_message = f"Internal server error: {type(exc).__name__}: {str(exc)}"

    error_response = ErrorResponse(
        success=False,
        error=error_message,
        request_id=request_id,
    )

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_response.model_dump(exclude_none=True),
    )
