"""
File Upload Validation Utilities

This module provides validation functions for file uploads, especially base64-encoded images.
"""

import base64
import re

from fastapi import HTTPException, status

from config.constants import (
    ALLOWED_IMAGE_TYPES,
    MAX_BASE64_SIZE_BYTES,
    MAX_FILE_SIZE_BYTES,
    MAX_IMAGE_HEIGHT,
    MAX_IMAGE_WIDTH,
    MIN_IMAGE_HEIGHT,
    MIN_IMAGE_WIDTH,
)


def validate_base64_image(base64_data: str) -> tuple[str, bytes]:
    """
    Validate and parse base64-encoded image data.

    Args:
        base64_data: Base64-encoded image string, optionally with data URL prefix

    Returns:
        Tuple of (content_type, decoded_bytes)

    Raises:
        HTTPException: If validation fails
    """
    if not base64_data or not isinstance(base64_data, str):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image data is required and must be a string",
        )

    base64_length = len(base64_data)
    if base64_length > MAX_BASE64_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Image size exceeds maximum allowed size of\
                {MAX_FILE_SIZE_BYTES / (1024 * 1024):.1f} MB",
        )

    content_type = None
    base64_string = base64_data

    if base64_data.startswith("data:"):
        match = re.match(r"data:([^;]+);base64,", base64_data)
        if match:
            content_type = match.group(1)
            base64_string = base64_data.split("base64,", 1)[1]
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid data URL format. Expected format: data:image/type;base64,...",
            )

    if content_type and content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid image type: {content_type}.\
            Allowed types: {', '.join(sorted(ALLOWED_IMAGE_TYPES))}",
        )

    try:
        decoded_bytes = base64.b64decode(base64_string, validate=True)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid base64 encoding: {str(e)}",
        )

    if len(decoded_bytes) > MAX_FILE_SIZE_BYTES:
        size_mb = len(decoded_bytes) / (1024 * 1024)
        max_mb = MAX_FILE_SIZE_BYTES / (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Decoded image size ({size_mb:.1f} MB) exceeds max allowed ({max_mb:.1f} MB)",
        )

    if not content_type:
        content_type = _detect_image_type(decoded_bytes)
        if not content_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not determine image type. Please use data URL format\
                    or ensure valid image file",
            )

    return content_type, decoded_bytes


def _detect_image_type(image_bytes: bytes) -> str | None:
    """
    Detect image type from file signature (magic bytes).

    Args:
        image_bytes: The image file bytes

    Returns:
        MIME type string or None if unknown
    """
    if len(image_bytes) < 4:
        return None

    # PNG signature: 89 50 4E 47
    if image_bytes[:4] == b"\x89PNG":
        return "image/png"

    # JPEG signature: FF D8 FF
    if image_bytes[:3] == b"\xff\xd8\xff":
        return "image/jpeg"

    # GIF signature: GIF87a or GIF89a
    if image_bytes[:6] in [b"GIF87a", b"GIF89a"]:
        return "image/gif"

    # WebP signature: RIFF...WEBP
    if len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"

    # SVG (text-based, check for SVG tag)
    try:
        start = image_bytes[:200].decode("utf-8", errors="ignore").strip()
        if start.startswith("<svg") or "<?xml" in start:
            return "image/svg+xml"
    except Exception:
        pass

    return None


def validate_image_dimensions(image_bytes: bytes) -> None:
    """
    Validate image dimensions (basic check using PIL if available).

    Args:
        image_bytes: The image file bytes

    Raises:
        HTTPException: If dimensions are invalid or image cannot be read
    """
    try:
        import io

        from PIL import Image

        image = Image.open(io.BytesIO(image_bytes))
        width, height = image.size

        if width < MIN_IMAGE_WIDTH or height < MIN_IMAGE_HEIGHT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Image dimensions ({width}x{height}) are too small.\
                Minimum: {MIN_IMAGE_WIDTH}x{MIN_IMAGE_HEIGHT}",
            )

        if width > MAX_IMAGE_WIDTH or height > MAX_IMAGE_HEIGHT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Image dimensions ({width}x{height}) are too large. \
                    Maximum: {MAX_IMAGE_WIDTH}x{MAX_IMAGE_HEIGHT}",
            )

    except ImportError:
        pass
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not validate image dimensions: {str(e)}",
        )


def validate_sku(sku: str) -> None:
    """
    Validate SKU format.

    Args:
        sku: The SKU string to validate

    Raises:
        HTTPException: If SKU is invalid
    """
    from config.constants import MAX_SKU_LENGTH, MIN_SKU_LENGTH

    if not sku or not isinstance(sku, str):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SKU is required and must be a string",
        )

    sku = sku.strip()

    if len(sku) < MIN_SKU_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SKU must be at least {MIN_SKU_LENGTH} characters long",
        )

    if len(sku) > MAX_SKU_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SKU must be no more than {MAX_SKU_LENGTH} characters long",
        )

    if not re.match(r"^[a-zA-Z0-9_ -]+$", sku):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SKU can only contain letters, numbers, hyphens, underscores, and spaces",
        )


def validate_url(url: str, field_name: str = "URL") -> None:
    """
    Validate URL format.

    Args:
        url: The URL string to validate
        field_name: Name of the field for error messages

    Raises:
        HTTPException: If URL is invalid
    """
    if not url or not isinstance(url, str):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} is required and must be a string",
        )

    url = url.strip()

    url_pattern = re.compile(
        r"^https?://"  # http:// or https://
        r"(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|"  # domain...
        r"localhost|"  # localhost...
        r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"  # ...or ip
        r"(?::\d+)?"  # optional port
        r"(?:/?|[/?]\S+)$",
        re.IGNORECASE,
    )

    if not url_pattern.match(url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field_name} format. Must be a valid HTTP/HTTPS URL",
        )


def get_content_type_from_base64(base64_data: str) -> str:
    """
    Extract content type from base64 data URL.

    Args:
        base64_data: Base64-encoded image string, optionally with data URL prefix

    Returns:
        Content type string (defaults to "image/png" if not found)
    """
    if base64_data.startswith("data:"):
        match = re.match(r"data:([^;]+);base64,", base64_data)
        if match:
            return match.group(1)
    return "image/png"


def get_file_extension_from_content_type(content_type: str) -> str:
    """
    Get file extension from content type.

    Args:
        content_type: MIME content type string

    Returns:
        File extension string (defaults to "png" if unknown)
    """
    content_type_map = {
        "image/png": "png",
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/gif": "gif",
        "image/webp": "webp",
        "image/svg+xml": "svg",
    }
    return content_type_map.get(content_type, "png")
