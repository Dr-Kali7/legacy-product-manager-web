"""
Utilities for product file validation and cleanup used by product routes/services.
"""

import base64
import mimetypes
import os
import re

from fastapi import HTTPException, status

from services.firebase_manager import FirebaseManager
from utils.logging_config import get_logger

logger = get_logger(__name__)


class ProductFileService:
    """Encapsulate product file helpers so API routers stay thin."""

    def __init__(self) -> None:
        self.firebase_manager = FirebaseManager()

    def delete_files_by_url(self, file_urls: list[str]) -> None:
        """Delete product-related files from Firebase Storage."""
        try:
            for file_url in file_urls:
                if file_url:
                    self.firebase_manager.delete_file_by_url(file_url)
        except Exception as e:
            logger.error(f"Error deleting product files: {e}")

    def sanitize_file_name(self, filename: str) -> str:
        """Sanitize uploaded product file name."""
        base_name = os.path.basename(filename).strip() or "file"
        return re.sub(r"[^A-Za-z0-9._-]+", "_", base_name)

    def get_file_extension(self, content_type: str, filename: str) -> str:
        """Resolve a safe extension for a file."""
        guessed_extension = mimetypes.guess_extension(content_type or "")
        if guessed_extension:
            return guessed_extension.lstrip(".")

        _, extension = os.path.splitext(filename)
        if extension:
            return extension.lstrip(".").lower()

        return "bin"

    def validate_base64_file(self, base64_data: str) -> bytes:
        """Validate and decode base64 file data."""
        if not base64_data or not isinstance(base64_data, str):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File data is required and must be a string",
            )

        try:
            raw_data = (
                base64_data.split("base64,", 1)[1] if "base64," in base64_data else base64_data
            )
            return base64.b64decode(raw_data)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid base64 file data",
            ) from e

    def validate_certificate_content_type(self, content_type: str) -> None:
        """Validate allowed certificate content types."""
        if content_type == "application/pdf":
            return
        if content_type.startswith("image/"):
            return
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Certificates must be PDF or image files",
        )


product_file_service = ProductFileService()
