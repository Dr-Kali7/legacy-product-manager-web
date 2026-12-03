"""
External access API models and schemas.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class ExternalAccessDimensions(BaseModel):
    """Dimensions returned by the external access product feed."""

    weight: float | None = Field(None, description="Product weight")
    length: float | None = Field(None, description="Product length")
    width: float | None = Field(None, description="Product width")
    height: float | None = Field(None, description="Product height")


class ExternalAccessProduct(BaseModel):
    """Filtered product payload exposed through the external access API."""

    title: str | None = Field(None, description="Product title")
    barcode: str | None = Field(None, description="Primary barcode")
    sku: str = Field(..., description="Product SKU")
    ecommerce_image: str | None = Field(None, description="Primary e-commerce image URL")
    stock: int = Field(0, description="Current stock quantity")
    brand: str | None = Field(None, description="Product brand")
    category: str | None = Field(None, description="Product category")
    measurement: str | None = Field(None, description="Product measurement")
    dimensions: ExternalAccessDimensions = Field(
        default_factory=ExternalAccessDimensions,
        description="Product dimensions",
    )


class ExternalAccessProductsResponse(BaseModel):
    """Paginated external access product response."""

    products: list[ExternalAccessProduct]
    total: int = Field(..., ge=0, description="Total number of matching products")
    page: int = Field(..., ge=1, description="Current page number")
    per_page: int = Field(..., ge=1, description="Number of products per page")
    total_pages: int = Field(..., ge=0, description="Total number of pages")


class ExternalAccessFieldDefinition(BaseModel):
    """One allowed external access field description."""

    field: str = Field(..., description="Field name returned by the external access API")
    label: str = Field(..., description="Human-readable field label")
    description: str = Field(..., description="Short description of the field")


class ExternalAccessFieldsResponse(BaseModel):
    """List of allowed fields for partner consumers."""

    fields: list[ExternalAccessFieldDefinition]


class ExternalAccessHealthResponse(BaseModel):
    """Basic public health response for partner integrations."""

    status: str = Field(..., description="Service availability status")
    service: str = Field(..., description="Service name")
    version: str = Field(..., description="Public API version")


class ExternalAccessLookupItemsResponse(BaseModel):
    """Simple list response for partner lookups such as brands or categories."""

    items: list[str] = Field(
        default_factory=list,
        description="Sorted unique values available for the lookup endpoint",
    )


class ExternalAccessApiKeyBase(BaseModel):
    """Base metadata for an external access API key."""

    api_key_name: str = Field(..., min_length=1, max_length=255, description="API key name")
    notes: str | None = Field(None, description="Optional internal notes")
    is_active: bool = Field(True, description="Whether the key is active")


class ExternalAccessApiKeyCreate(ExternalAccessApiKeyBase):
    """Request model for creating an external access API key."""


class ExternalAccessApiKeyUpdate(BaseModel):
    """Request model for updating an external access API key."""

    api_key_name: str | None = Field(
        None,
        min_length=1,
        max_length=255,
        description="API key name",
    )
    notes: str | None = Field(None, description="Optional internal notes")
    is_active: bool | None = Field(None, description="Whether the key is active")


class ExternalAccessApiKeyResponse(ExternalAccessApiKeyBase):
    """Stored metadata returned to admin users."""

    id: str = Field(..., description="External access key identifier")
    key_prefix: str = Field(..., description="Visible key prefix for recognition")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    last_used_at: datetime | None = Field(None, description="Last time the key was used")


class ExternalAccessApiKeyCreateResponse(BaseModel):
    """Response returned immediately after creating or recreating an API key."""

    key: ExternalAccessApiKeyResponse
    api_key: str = Field(..., description="Raw API key shown only once")


class ExternalAccessApiKeysResponse(BaseModel):
    """List response for admin key management."""

    keys: list[ExternalAccessApiKeyResponse]
