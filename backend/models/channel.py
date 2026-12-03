"""
Channel Models and Schemas

This module contains Pydantic models for channel management (similar to brands).
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

from utils.price_formula_validation import validate_price_formula


class ChannelProvider(StrEnum):
    """Channel provider"""

    SHOPIFY = "shopify"
    TIKTOK = "tiktok"
    TEMU = "temu"
    AMAZON = "amazon"


class ChannelBase(BaseModel):
    """Base model for channel data"""

    id: str | None = Field(None, description="Unique identifier for the channel")
    name: str = Field(..., description="Channel name")
    provider: ChannelProvider | None = Field(None, description="Channel provider (e.g. shopify)")
    description: str | None = Field(None, description="Channel description")
    country: str | None = Field(None, description="Channel country")
    image_url: str | None = Field(
        None, description="Link to the channel image stored in Firebase Storage"
    )
    authorized_brands: list[str] | None = Field(
        default_factory=list, description="List of authorized brand IDs"
    )
    commisions: dict[str, dict] | None = Field(
        default_factory=dict,
        description="Channel commisions (google taxonomy category -> commision percentage)",
    )
    min_price_formula: str | None = Field(None, description="Minimum price formula")
    max_price_formula: str | None = Field(None, description="Maximum price formula")
    created_at: datetime | None = Field(None, description="Creation date")
    updated_at: datetime | None = Field(None, description="Last updated date")


class ChannelCreate(BaseModel):
    """Model for creating a channel - accepts base64 image from frontend"""

    name: str = Field(..., min_length=1, description="Channel name")
    provider: ChannelProvider | None = Field(None, description="Channel provider")
    description: str | None = Field(None, description="Channel description")
    country: str = Field(..., min_length=1, description="Channel country")
    image: str | None = Field(None, description="Base64 encoded image (data:image/...)")

    @field_validator("name", "country", mode="before")
    @classmethod
    def strip_required_text(cls, v: str) -> str:
        return v.strip()


class ChannelUpdate(BaseModel):
    """Model for updating a channel - accepts base64 image from frontend"""

    name: str | None = Field(None, description="Channel name")
    description: str | None = Field(None, description="Channel description")
    provider: ChannelProvider | None = Field(None, description="Channel provider")
    country: str | None = Field(None, description="Channel country")
    image: str | None = Field(None, description="Base64 encoded image (data:image/...)")
    delete_image: bool | None = Field(False, description="Whether to delete the existing image")
    authorized_brands: list[str] | None = Field(None, description="List of authorized brand IDs")
    min_price_formula: str | None = Field(None, description="Minimum price formula")
    max_price_formula: str | None = Field(None, description="Maximum price formula")
    commisions: dict[str, dict] | None = Field(
        None, description="Channel commisions (google taxonomy category -> commision percentage)"
    )

    @field_validator("min_price_formula", "max_price_formula")
    @classmethod
    def validate_price_formula_fields(cls, v: str | None) -> str | None:
        ok, result = validate_price_formula(v)
        if not ok:
            raise ValueError(result)
        return result


class ChannelResponse(BaseModel):
    """Model for channel response"""

    id: str
    name: str
    description: str | None = None
    provider: ChannelProvider | None = Field(None, description="Channel provider")
    min_price_formula: str | None = Field(None, description="Minimum price formula")
    max_price_formula: str | None = Field(None, description="Maximum price formula")
    image_url: str | None = None
    country: str | None = None
    authorized_brands: list[str] = Field(
        default_factory=list, description="List of authorized brand IDs"
    )
    commisions: dict[str, dict] | None = Field(
        default_factory=dict,
        description="Channel commisions (google taxonomy category -> commision percentage)",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="Creation date")
    updated_at: datetime = Field(default_factory=datetime.now, description="Last updated date")


class ExportChannelDataItem(ChannelResponse):
    """Model for export channel data response"""

    products_count: int
    min_price: float
    max_price: float


class ExportChannelDataResponse(BaseModel):
    """Model for export channel data response"""

    items: list[ExportChannelDataItem]
    total: int


class ChannelsListResponse(BaseModel):
    """Model for channels list response"""

    channels: list[ChannelResponse]
    total: int


class AddProductToChannelRequest(BaseModel):
    """Model for adding a product to a channel"""

    product_sku: str = Field(..., description="SKU of the product to add to the channel")


class AddProductToChannelResponse(BaseModel):
    """Model for add product to channel response"""

    success: bool
    channel_id: str
    channel_name: str | None = None
    product_sku: str
    message: str | None = None
    error: str | None = None


class ChannelProductsDiffResponse(BaseModel):
    """PIM vs marketplace: SKUs active in PIM on this channel but not in marketplace listing."""

    diff_products: list
    channel_products_count: int = Field(
        ...,
        description="Products returned by the marketplace listing (external API).",
    )
    pim_active_count: int = Field(
        0,
        description="Products counted as active on this channel in the PIM for the diff.",
    )
    all_products_count: int
    diff_count: int
    diff_products_truncated: bool = False
    diff_products_limit: int = 200
    channel_id: str
    channel_name: str | None = None
    pim_active_uses_all_products_testing: bool = Field(
        False,
        description="When true, every catalog product was treated as PIM-active (testing).",
    )
    marketplace_fetch_placeholder: bool = Field(
        True,
        description="When true, marketplace SKUs came from a stub, not the real channel API.",
    )
    error: str | None = None


class ChannelProductsSummaryItem(BaseModel):
    """Summary row per channel for the 'Products by Channel' export (Sheet 1)."""

    channel_id: str
    channel_name: str
    channel_country: str | None = None
    min_price: float = 0
    max_price: float = 1000
    products_count: int = 0
    products: list[str] = Field(
        default_factory=list,
        description="List of product SKUs belonging to this channel",
    )


class ExportProductsByChannelsResponse(BaseModel):
    """Aggregated payload for the 3-sheet 'Products by Channel' export."""

    channel_summaries: list[ChannelProductsSummaryItem]
    channel_details: list[ExportChannelDataItem]
    products: list[dict]


class ChannelsPushedResponse(BaseModel):
    """Model for channels pushed response for a product"""

    succeed_channel_names: list[str]
    failed_channel_names: list[str]
