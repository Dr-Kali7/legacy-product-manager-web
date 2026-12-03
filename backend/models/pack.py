"""
Pack Models and Schemas

This module contains Pydantic models for pack management.
"""

import uuid

from pydantic import BaseModel, Field

from config.settings import Settings
from utils.logging_config import get_logger

logger = get_logger(__name__)
settings = Settings()


class PackProduct(BaseModel):
    """Pack product model."""

    sku: str = Field(..., description="Pack product SKU")
    quantity: int = Field(0, description="Pack product quantity")


class PackCreate(BaseModel):
    """Pack create model."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Pack ID")
    pack_name: str = Field(..., description="Pack name")
    products: list[PackProduct] = Field(default_factory=list, description="Pack products")


class PackUpdate(BaseModel):
    """Pack update model."""

    pack_name: str | None = Field(None, description="Pack name")
    products: list[PackProduct] | None = Field(None, description="Pack products")


class PackResponse(BaseModel):
    """Pack response model."""

    id: str = Field(..., description="Pack ID")
    pack_name: str = Field(..., description="Pack name")
    products: list[PackProduct] = Field(default_factory=list, description="Pack products")
    pack_image_url: str | None = Field(None, description="Pack image URL")


class PacksListResponse(BaseModel):
    """Packs list response model."""

    packs: list[PackResponse] = Field(default_factory=list, description="Packs")
    # total: int = Field(0, description="Total packs")
    # page: int = Field(1, description="Page number")
    # per_page: int = Field(20, description="Items per page")
    # filters: Dict[str, Any] = {}
