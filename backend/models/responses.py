"""
Standard Response Models

This module provides standardized response models for consistent API responses
across all endpoints.
"""

from datetime import UTC, datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class StandardResponse(BaseModel, Generic[T]):
    """Standard response wrapper for all API responses.

    Provides consistent structure with success flag, data, optional error,
    and request ID for tracing.
    """

    success: bool = Field(..., description="Whether the request was successful")
    data: T | None = Field(None, description="Response data (present if success is true)")
    error: str | None = Field(None, description="Error message (present if success is false)")
    request_id: str | None = Field(None, description="Request ID for tracing")
    timestamp: str | None = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="Response timestamp in ISO format",
    )


class ErrorResponse(BaseModel):
    """Standard error response model."""

    success: bool = Field(False, description="Always false for error responses")
    error: str = Field(..., description="Error message")
    request_id: str | None = Field(None, description="Request ID for tracing")
    details: dict[str, Any] | None = Field(None, description="Additional error details")
    timestamp: str | None = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="Response timestamp in ISO format",
    )


class ValidationErrorResponse(BaseModel):
    """Validation error response model."""

    success: bool = Field(False, description="Always false for validation errors")
    error: str = Field("Validation failed", description="Error message")
    request_id: str | None = Field(None, description="Request ID for tracing")
    validation_errors: list[dict[str, Any]] = Field(..., description="List of validation errors")
    timestamp: str | None = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="Response timestamp in ISO format",
    )


class SuccessResponse(BaseModel, Generic[T]):
    """Success response model with data."""

    success: bool = Field(True, description="Always true for success responses")
    data: T = Field(..., description="Response data")
    request_id: str | None = Field(None, description="Request ID for tracing")
    message: str | None = Field(None, description="Optional success message")
    timestamp: str | None = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="Response timestamp in ISO format",
    )


class PaginatedResponse(BaseModel, Generic[T]):
    """Paginated response model."""

    success: bool = Field(True, description="Always true for paginated responses")
    data: list[T] = Field(..., description="List of items in current page")
    total: int = Field(..., ge=0, description="Total number of items")
    page: int = Field(..., ge=1, description="Current page number")
    per_page: int = Field(..., ge=1, description="Items per page")
    total_pages: int = Field(..., ge=0, description="Total number of pages")
    request_id: str | None = Field(None, description="Request ID for tracing")
    timestamp: str | None = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="Response timestamp in ISO format",
    )


class MessageResponse(BaseModel):
    """Simple message response model."""

    success: bool = Field(True, description="Whether the operation was successful")
    message: str = Field(..., description="Response message")
    request_id: str | None = Field(None, description="Request ID for tracing")
    timestamp: str | None = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="Response timestamp in ISO format",
    )
