"""
Custom Exception Classes

This module defines custom exception classes for consistent error handling
throughout the application.
"""

from typing import Any


class ProductManagerException(Exception):
    """Base exception for all Product Manager exceptions."""

    def __init__(
        self,
        message: str,
        details: dict[str, Any] | None = None,
        status_code: int = 500,
    ):
        """
        Initialize exception.

        Args:
            message: Human-readable error message
            details: Optional dictionary with additional error details
            status_code: HTTP status code for API responses
        """
        super().__init__(message)
        self.message = message
        self.details = details or {}
        self.status_code = status_code


class ValidationError(ProductManagerException):
    """Raised when input validation fails."""

    def __init__(
        self,
        message: str,
        field: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        """
        Initialize validation error.

        Args:
            message: Error message
            field: Field name that failed validation
            details: Additional validation details
        """
        validation_details = details or {}
        if field:
            validation_details["field"] = field

        super().__init__(message, details=validation_details, status_code=400)


class NotFoundError(ProductManagerException):
    """Raised when a requested resource is not found."""

    def __init__(
        self,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        """
        Initialize not found error.

        Args:
            resource_type: Type of resource (e.g., "Product", "User")
            resource_id: ID of the resource that was not found
            details: Additional details
        """
        message = f"{resource_type} not found"
        if resource_id:
            message += f": {resource_id}"

        not_found_details = details or {}
        not_found_details["resource_type"] = resource_type
        if resource_id:
            not_found_details["resource_id"] = resource_id

        super().__init__(message, details=not_found_details, status_code=404)


class FirebaseError(ProductManagerException):
    """Raised when Firebase operations fail."""

    def __init__(
        self,
        message: str,
        operation: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        """
        Initialize Firebase error.

        Args:
            message: Error message
            operation: Operation that failed (e.g., "get_product", "update_document")
            details: Additional error details
        """
        firebase_details = details or {}
        if operation:
            firebase_details["operation"] = operation

        super().__init__(f"Firebase error: {message}", details=firebase_details, status_code=500)


class RedisError(ProductManagerException):
    """Raised when Redis operations fail."""

    def __init__(
        self,
        message: str,
        operation: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        """
        Initialize Redis error.

        Args:
            message: Error message
            operation: Operation that failed (e.g., "get_product")
            details: Additional error details
        """
        redis_details = details or {}
        if operation:
            redis_details["operation"] = operation

        super().__init__(f"Redis error: {message}", details=redis_details, status_code=500)


class DatabaseError(ProductManagerException):
    """Raised when database operations fail."""

    def __init__(
        self,
        message: str,
        operation: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        """
        Initialize database error.

        Args:
            message: Error message
            operation: Operation that failed
            details: Additional error details
        """
        db_details = details or {}
        if operation:
            db_details["operation"] = operation

        super().__init__(f"Database error: {message}", details=db_details, status_code=500)


class AuthorizationError(ProductManagerException):
    """Raised when user lacks required permissions."""

    def __init__(
        self,
        message: str = "Insufficient permissions",
        details: dict[str, Any] | None = None,
    ):
        """
        Initialize authorization error.

        Args:
            message: Error message
            details: Additional details
        """
        super().__init__(message, details=details or {}, status_code=403)


class AuthenticationError(ProductManagerException):
    """Raised when authentication fails."""

    def __init__(
        self,
        message: str = "Authentication failed",
        details: dict[str, Any] | None = None,
    ):
        """
        Initialize authentication error.

        Args:
            message: Error message
            details: Additional details
        """
        super().__init__(message, details=details or {}, status_code=401)
