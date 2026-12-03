"""
Category Models and Schemas

This module contains Pydantic models for category management.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class Category(BaseModel):
    """Base model for category data"""

    id: str = Field(..., description="Unique identifier for the category")
    name: str = Field(..., description="Category name")
    metafields: list[str] = Field(default_factory=list, description="Category metafields")

    @field_validator("metafields", mode="before")
    @classmethod
    def validate_metafields(cls, v: list | dict) -> list:
        if isinstance(v, dict):
            return list(v.keys())
        return v

    created_at: datetime | None = Field(None, description="Creation date")
    updated_at: datetime | None = Field(None, description="Last updated date")
    children: list[Category] = Field(default_factory=list, description="Children categories")


class CategoryUpdate(BaseModel):
    """Model for updating a category"""

    id: str = Field(..., description="Category ID")
    metafields: list[str] = Field(default_factory=list, description="Category metafields")


class CategoryResponse(BaseModel):
    """Model for category response"""

    id: str
    name: str
    metafields: list[str] = Field(default_factory=list, description="Category metafields")
    created_at: datetime | None = Field(None, description="Creation date")
    updated_at: datetime | None = Field(None, description="Last updated date")
    children: list[Category] = Field(default_factory=list, description="Children categories")
    bound_metafields: list[str] = Field(default_factory=list, description="Bound metafields")


class CategoriesListResponse(BaseModel):
    """Model for categories list response"""

    categories: list[Category]
    total: int
