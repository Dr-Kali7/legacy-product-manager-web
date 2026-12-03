"""
Product Family Models and Schemas

This module contains Pydantic models for product families — a lightweight
Firestore record representing multiple connected PIM products (e.g. size
variants of the same fragrance) combined into one Shopify listing with
native variants. Lives in its own collection, separate from `products`.
"""

from datetime import datetime

from pydantic import BaseModel, Field

from models.product import ProductEcommerceImage


class ProductFamilyBase(BaseModel):
    """Base model for product family data."""

    title: str = Field(..., description="Title shown for the combined Shopify product")
    title_languages: dict[str, str] | None = Field(
        default_factory=dict, description="Per-language title overrides"
    )
    desc_html: str | None = Field(None, description="Description HTML for the host product")
    desc_html_languages: dict[str, str] | None = Field(
        default_factory=dict, description="Per-language description HTML overrides"
    )
    vendor: str | None = Field(None, description="Vendor/brand shown on the host product")
    category_id: str | None = Field(None, description="Category ID for the host product")
    category_path: str | None = Field(None, description="Human-readable category path")
    ecommerce_images: list[ProductEcommerceImage] | None = Field(
        default_factory=list, description="Host-level images pushed to Shopify"
    )
    variant_option_name: str = Field(
        "Size", description="Shopify option name used for all members, e.g. 'Size'"
    )
    member_skus: list[str] = Field(
        default_factory=list, description="PIM product SKUs that are members of this family"
    )
    shopify_product_ids: dict[str, str] = Field(
        default_factory=dict,
        description="channel_id -> Shopify product GID, so repeat pushes update in place",
    )


class ProductFamilyCreate(ProductFamilyBase):
    """Model for creating a product family."""


class ProductFamilyUpdate(BaseModel):
    """Model for updating a product family — all fields optional."""

    title: str | None = None
    title_languages: dict[str, str] | None = None
    desc_html: str | None = None
    desc_html_languages: dict[str, str] | None = None
    vendor: str | None = None
    category_id: str | None = None
    category_path: str | None = None
    ecommerce_images: list[ProductEcommerceImage] | None = None
    variant_option_name: str | None = None
    member_skus: list[str] | None = None
    shopify_product_ids: dict[str, str] | None = None


class ProductFamilyResponse(ProductFamilyBase):
    """Model for product family response."""

    family_id: str
    created_at: datetime = Field(default_factory=datetime.now, description="Creation date")
    created_by: str | None = Field(None, description="Username that created this family")


class ProductFamiliesListResponse(BaseModel):
    """Model for product families list response."""

    families: list[ProductFamilyResponse]
    total: int


class ProductFamilyCombineRequest(BaseModel):
    """Request body for combining existing standalone products into one family."""

    primary_sku: str = Field(..., description="SKU whose title/vendor/category seed the new family")
    member_skus: list[str] = Field(
        ..., description="SKUs to combine as members alongside the primary"
    )
