"""
Image Models and Schemas

This module contains Pydantic models for image management.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ImageBase(BaseModel):
    """Base model for image data"""

    id: str | None = Field(None, description="Unique identifier for the image")
    filename: str | None = Field(None, description="Image filename")
    alt_text: str | None = Field(None, description="Alt text for the image")
    url: str | None = Field(None, description="Image URL")
    shopify_url: str | None = Field(None, description="Current Shopify CDN image URL")
    size: int | None = Field(None, description="Image size in bytes")
    shopify_image_id: str | None = Field(None, description="Shopify image ID")
    created_at: datetime | None = Field(None, description="Creation date")


class ImageCreate(ImageBase):
    """Model for creating an image"""

    base_64: str = Field(..., description="Base64 encoded image")
    size: int = Field(..., description="Image size in bytes")
    filename: str = Field(..., description="Image filename")


class ImageUpdate(ImageBase):
    """Model for updating an image"""

    filename: str | None = Field(None, description="Image filename")
    alt_text: str | None = Field(None, description="Alt text for the image")


class ImageUpdateByUrl(BaseModel):
    """Model for updating an image by its current URL."""

    image_url: str = Field(..., description="Current image URL")
    filename: str | None = Field(None, description="Image filename")
    alt_text: str | None = Field(None, description="Alt text for the image")
    product_sku: str | None = Field(None, description="Optional product SKU to update directly")


class ImageRenameSyncStatusResponse(BaseModel):
    """Background sync status for renamed images."""

    task_id: str
    status: str
    errors: list[str] = Field(default_factory=list)


class ImageDelete(ImageBase):
    """Model for deleting an image"""

    id: str = Field(..., description="Image ID")
    url: str = Field(..., description="Image URL")


class ImageResponse(ImageBase):
    """Model for image response"""

    id: str
    filename: str
    url: str
    created_at: datetime = Field(default_factory=datetime.now, description="Creation date")


class ImageRenameResponse(ImageResponse):
    """Response model for image rename requests."""

    sync_task_id: str | None = Field(None, description="Background sync task identifier")


class ImagesListResponse(BaseModel):
    """Model for images list response"""

    images: list[ImageResponse]
    total: int


class AIImageSourceBase64Request(BaseModel):
    """Request model for converting an existing image URL to base64."""

    image_url: str = Field(..., description="Existing image URL to fetch and convert")


class AIImageSourceBase64Response(BaseModel):
    """Response model for an existing image converted to base64."""

    image_base64: str = Field(..., description="Image as a base64 data URL")


class AIImageSaveRequest(BaseModel):
    """Request model for saving an AI image into the media library."""

    image_base64: str = Field(..., description="Generated image as base64 data URL")
    provider: Literal["gemini", "chatgpt"] = Field(
        ..., description="AI provider label for the generated image"
    )
    filename: str | None = Field(None, description="Optional target filename for the saved image")
    alt_text: str | None = Field(None, description="Optional alt text for the saved image")


class AIImageBatchJobCreateRequest(BaseModel):
    """Request model for creating an asynchronous AI image batch job."""

    image_base64: str = Field(..., description="Source image as base64 data URL")
    image_source: Literal["logistics", "ecommerce"] = Field(
        ..., description="Selected source bucket for the input image"
    )
    prompts: list[str] = Field(..., min_length=1, description="Prompt list to queue")
    product_sku: str | None = Field(None, description="Optional related product SKU")
    source_image_filename: str | None = Field(
        None, description="Optional source filename for traceability"
    )
    temporary_openai_api_key: str | None = Field(
        None, description="Optional one-time OpenAI API key override"
    )
    temporary_gemini_api_key: str | None = Field(
        None, description="Optional one-time Gemini API key override"
    )


class AIImageBatchResultResponse(BaseModel):
    """Result item returned for an asynchronous AI image generation."""

    id: str
    prompt_id: str
    provider: str
    model_key: str
    model_name: str
    status: str
    storage_url: str | None = None
    source_content_type: str | None = None
    width: int | None = None
    height: int | None = None
    error_message: str | None = None
    selected_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    completed_at: datetime | None = None


class AIImageBatchPromptResponse(BaseModel):
    """Prompt item for an asynchronous AI image generation job."""

    id: str
    prompt_text: str
    sort_order: int
    status: str
    created_at: datetime | None = None
    updated_at: datetime | None = None
    results: list[AIImageBatchResultResponse] = Field(default_factory=list)


class AIImageBatchJobResponse(BaseModel):
    """Full asynchronous AI image job payload."""

    id: str
    user_id: str
    username: str
    product_sku: str | None = None
    image_source: Literal["logistics", "ecommerce"]
    status: str
    selected_result_id: str | None = None
    openai_batch_id: str | None = None
    openai_batch_status: str | None = None
    gemini_batch_id: str | None = None
    gemini_batch_status: str | None = None
    scheduled_for: datetime
    submitted_at: datetime | None = None
    completed_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime
    prompts: list[AIImageBatchPromptResponse] = Field(default_factory=list)


class AIImageBatchJobListResponse(BaseModel):
    """Collection response for AI image jobs."""

    jobs: list[AIImageBatchJobResponse]
    total: int


class AIImageBatchSelectionRequest(BaseModel):
    """Select one generated render as the final image."""

    result_id: str = Field(..., description="Selected result identifier")
    filename: str | None = Field(None, description="Optional target filename for the saved image")
    alt_text: str | None = Field(None, description="Optional alt text for the saved image")


class LogisticsImageAnalysisRequest(BaseModel):
    """Request model for analyzing logistics images with GPT-4o vision."""

    image_urls: list[str] = Field(..., min_length=1, description="Logistics image URLs to analyze")
    product_sku: str | None = Field(None, description="Product SKU — used to persist the result")


class LogisticsImageAnalysisResponse(BaseModel):
    """Response model containing structured text extracted from logistics images."""

    formatted_text: str = Field(..., description="Extracted product data as formatted text")


class ShopifyMetafieldFileUploadRequest(BaseModel):
    """Upload an image to Shopify Files for use as a metafield file_reference value."""

    image: str = Field(..., description="Image as a data URL or base64")
    filename: str = Field("metafield.png", description="Filename hint for Shopify")
    lang: str | None = Field(None, description="Store locale key (e.g. en, fr)")


class ShopifyMetafieldFileUploadResponse(BaseModel):
    """Shopify MediaImage GID suitable for product metafield file_reference."""

    gid: str = Field(..., description="gid://shopify/MediaImage/...")
