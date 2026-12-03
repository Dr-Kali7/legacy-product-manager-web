"""
Metafield Models and Schemas

This module contains Pydantic models for metafield management.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class MetafieldBase(BaseModel):
    """Base model for metafield data"""

    id: str | None = Field(None, description="Unique identifier for the metafield")
    name: str = Field(default="", description="Human-readable label (Shopify EAV attribute name)")
    value_type: str = Field(default="normal_text", description="Value type")
    shopify_type: str = Field(default="multi_line_text_field", description="Shopify type")
    default_value: str = Field(default="", description="Default value")
    value_options: list[str] = Field(default_factory=list, description="Value options")
    source: str = Field(default="pim", description="Source")
    channel_ids: list[str] = Field(default_factory=list, description="Channel locales")
    created_at: datetime = Field(default_factory=datetime.now, description="Creation date")
    updated_at: datetime = Field(default_factory=datetime.now, description="Last updated date")


class MetafieldCreate(MetafieldBase):
    """Model for creating a metafield"""

    id: str | None = Field(None, description="Unique identifier for the metafield")
    categories_to_bind: list[str] = Field(default_factory=list, description="Categories to bind")


class MetafieldUpdate(MetafieldBase):
    """Model for updating a metafield"""

    categories_to_bind: list[str] = Field(default_factory=list, description="Categories to bind")


class MetafieldResponse(MetafieldBase):
    """Model for metafield response"""


class MetafieldsListResponse(BaseModel):
    """Model for metafields list response"""

    metafields: list[MetafieldResponse]
    total: int
