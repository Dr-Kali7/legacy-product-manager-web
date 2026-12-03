"""
Configuration API Routes

This module contains configuration and settings API endpoints.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from auth.jwt import get_current_super_admin_user
from models.user import User
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()


class ColumnConfig(BaseModel):
    """Column configuration model."""

    field: str
    visible: bool = True
    width: int = 150
    sortable: bool = True
    filterable: bool = True


class AppConfig(BaseModel):
    """Application configuration model."""

    columns: list[ColumnConfig]
    theme: str = "light"
    language: str = "en"
    pagination_size: int = 20
    auto_save: bool = True


default_config = AppConfig(
    columns=[
        ColumnConfig(field="title", visible=True, width=200),
        ColumnConfig(field="brand", visible=True, width=120),
        ColumnConfig(field="category", visible=True, width=120),
        ColumnConfig(field="price", visible=True, width=100),
        ColumnConfig(field="stock_quantity", visible=True, width=100),
        ColumnConfig(field="status", visible=True, width=100),
        ColumnConfig(field="created_at", visible=True, width=150),
        ColumnConfig(field="updated_at", visible=False, width=150),
    ],
    theme="light",
    language="en",
    pagination_size=20,
    auto_save=True,
)


@router.get("/", response_model=AppConfig)
async def get_config(current_user: User = Depends(get_current_super_admin_user)) -> AppConfig:
    """Get application configuration."""
    return default_config


@router.put("/", response_model=AppConfig)
async def update_config(
    config: AppConfig, current_user: User = Depends(get_current_super_admin_user)
) -> AppConfig:
    """Update application configuration."""
    global default_config
    default_config = config
    return default_config


@router.get("/columns/", response_model=list[ColumnConfig])
async def get_column_config(
    current_user: User = Depends(get_current_super_admin_user),
) -> list[ColumnConfig]:
    """Get column configuration."""
    return default_config.columns


@router.put("/columns/", response_model=list[ColumnConfig])
async def update_column_config(
    columns: list[ColumnConfig], current_user: User = Depends(get_current_super_admin_user)
) -> list[ColumnConfig]:
    """Update column configuration."""
    global default_config
    default_config.columns = columns
    return default_config.columns


@router.get("/filters/")
async def get_available_filters(current_user: User = Depends(get_current_super_admin_user)) -> dict:
    """Get available filter options."""
    return {
        "brands": ["Brand A", "Brand B", "Brand C"],
        "categories": ["Electronics", "Clothing", "Books"],
        "statuses": ["active", "inactive", "draft"],
        "dangerous_goods": ["none", "class_1", "class_2", "class_3"],
        "sales_channels": ["Amazon", "eBay", "Shopify"],
    }
