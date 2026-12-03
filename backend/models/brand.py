"""
Brand Models and Schemas

This module contains Pydantic models for brand management.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class Address(BaseModel):
    address_line_1: str | None = Field(None, description="Address line 1")
    address_line_2: str | None = Field(None, description="Address line 2")
    country_region: str | None = Field(None, description="Country/region")
    zip_code: str | None = Field(None, description="Zip code")
    state_city_town: str | None = Field(None, description="State/city/town")


class CompanyInfo(BaseModel):
    company_name: str | None = Field(None, description="Company name")
    address: Address | None = Field(None, description="Company address")
    mobile: str | None = Field(None, description="Company mobile")
    email: str | None = Field(None, description="Company email")


class BrandBase(BaseModel):
    """Base model for brand data"""

    id: str | None = Field(None, description="Unique identifier for the brand")
    name: str = Field(..., description="Brand name")
    description: str | None = Field(None, description="Long description (editable in UI)")
    is_verified: bool = Field(False, description="Whether the brand is verified")
    logo_url: str | None = Field(
        None, description="Link to the single brand logo stored in Firebase Storage"
    )
    images: list[str] | None = Field(
        default_factory=list, description="List of URLs for additional brand images"
    )
    eu_responsible: CompanyInfo | None = Field(
        None, description="EU responsible company information"
    )
    created_at: datetime | None = Field(None, description="Creation date")
    updated_at: datetime | None = Field(None, description="Last updated date")


class BrandCreate(BaseModel):
    """Model for creating a brand - accepts base64 images from frontend"""

    name: str = Field(..., description="Brand name")
    description: str | None = Field(None, description="Long description")
    logo: str | None = Field(None, description="Base64 encoded logo image (data:image/...)")
    images: list[str] | None = Field(
        default_factory=list, description="List of base64 encoded images"
    )
    existing_images: list[str] | None = Field(
        default_factory=list, description="List of existing image URLs to keep"
    )
    images_to_delete: list[str] | None = Field(
        default_factory=list, description="List of image URLs to delete"
    )
    eu_responsible: CompanyInfo | None = Field(
        None, description="EU responsible company information"
    )


class BrandUpdate(BaseModel):
    """Model for updating a brand - accepts base64 images from frontend"""

    name: str | None = Field(None, description="Brand name")
    description: str | None = Field(None, description="Long description")
    is_verified: bool | None = Field(None, description="Whether the brand is verified")
    logo: str | None = Field(None, description="Base64 encoded logo image (data:image/...)")
    images: list[str] | None = Field(
        default_factory=list, description="List of base64 encoded new images"
    )
    existing_images: list[str] | None = Field(
        default_factory=list, description="List of existing image URLs to keep"
    )
    images_to_delete: list[str] | None = Field(
        default_factory=list, description="List of image URLs to delete"
    )
    eu_responsible: CompanyInfo | None = Field(
        None, description="EU responsible company information"
    )


class BrandResponse(BaseModel):
    """Model for brand response"""

    id: str
    name: str
    description: str | None = None
    logo_url: str | None = None
    images: list[str] = []
    eu_responsible: CompanyInfo | None = None
    is_verified: bool = Field(False, description="Whether the brand is verified")
    created_at: datetime = Field(default_factory=datetime.now, description="Creation date")
    updated_at: datetime = Field(default_factory=datetime.now, description="Last updated date")


class BrandsListResponse(BaseModel):
    """Model for brands list response"""

    brands: list[BrandResponse]
    total: int


class ExportBrandDataResponse(BaseModel):
    """Model for brand export response"""

    items: list[BrandResponse]
    total: int
