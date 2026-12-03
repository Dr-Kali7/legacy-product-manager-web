"""
Blog Models and Schemas

This module contains Pydantic models for blog management and Shopify sync.
"""

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class BlogTranslation(BaseModel):
    """Translated blog content for a specific language."""

    title: str = Field(..., description="Translated blog title")
    excerpt: str | None = Field(None, description="Translated blog excerpt")
    content: str = Field(..., description="Translated blog content")


class BlogSyncReference(BaseModel):
    """Shopify sync metadata for a single target store."""

    store_code: str = Field(..., description="Target Shopify store code")
    language: str = Field(..., description="Language used for the synced article")
    blog_id: str | None = Field(None, description="Shopify blog container ID")
    article_id: str | None = Field(None, description="Shopify article ID")
    article_handle: str | None = Field(None, description="Shopify article handle")
    synced_at: datetime | None = Field(None, description="Last sync attempt timestamp")
    status: str = Field("pending", description="Current sync status")
    last_sync_result: str | None = Field(None, description="Human-readable last sync result")
    error: str | None = Field(None, description="Last sync error if any")


class BlogBase(BaseModel):
    """Base blog model."""

    id: str = Field(..., description="Unique blog identifier")
    title: str = Field(..., min_length=1, max_length=255, description="Blog title")
    excerpt: str | None = Field(None, description="Short blog excerpt")
    content: str = Field(..., min_length=1, description="Blog content")
    image_url: str | None = Field(None, description="Optional featured image URL")
    image_alt_text: str | None = Field(None, description="Alt text for the featured image")
    author: str | None = Field(None, description="Blog author name")
    tags: list[str] = Field(default_factory=list, description="Blog tags")
    source_language: str = Field(
        "en",
        min_length=2,
        max_length=5,
        description="Source language",
    )
    source_store: str = Field(
        "FR", min_length=2, max_length=10, description="Primary Shopify store"
    )
    target_stores: list[str] = Field(
        default_factory=list,
        description="Additional Shopify stores that should receive translated copies",
    )
    shopify_blog_title: str = Field(
        "PIM Blog",
        description="Shopify blog container title used for publishing articles",
    )
    shopify_blog_handle: str | None = Field(
        None,
        description="Optional Shopify blog handle for the container",
    )
    is_published: bool = Field(False, description="Whether the blog should be published")
    translations: dict[str, BlogTranslation] = Field(
        default_factory=dict,
        description="Translated blog content keyed by language code",
    )
    sync_map: dict[str, BlogSyncReference] = Field(
        default_factory=dict,
        description="Shopify sync metadata keyed by store code",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Creation timestamp",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Last update timestamp",
    )


class BlogCreate(BaseModel):
    """Model for creating a blog entry."""

    title: str = Field(..., min_length=1, max_length=255, description="Blog title")
    excerpt: str | None = Field(None, description="Short blog excerpt")
    content: str = Field(..., min_length=1, description="Blog content")
    image_url: str | None = Field(None, description="Optional featured image URL")
    image_alt_text: str | None = Field(None, description="Alt text for the featured image")
    author: str | None = Field(None, description="Blog author name")
    tags: list[str] = Field(default_factory=list, description="Blog tags")
    source_language: str = Field(
        "en",
        min_length=2,
        max_length=5,
        description="Source language",
    )
    source_store: str = Field(
        "FR", min_length=2, max_length=10, description="Primary Shopify store"
    )
    target_stores: list[str] = Field(
        default_factory=list,
        description="Additional Shopify stores that should receive translated copies",
    )
    shopify_blog_title: str = Field(
        "PIM Blog",
        description="Shopify blog container title used for publishing articles",
    )
    shopify_blog_handle: str | None = Field(
        None,
        description="Optional Shopify blog handle for the container",
    )
    is_published: bool = Field(False, description="Whether the blog should be published")


class BlogUpdate(BaseModel):
    """Model for updating a blog entry."""

    title: str | None = Field(None, min_length=1, max_length=255, description="Blog title")
    excerpt: str | None = Field(None, description="Short blog excerpt")
    content: str | None = Field(None, min_length=1, description="Blog content")
    image_url: str | None = Field(None, description="Optional featured image URL")
    image_alt_text: str | None = Field(None, description="Alt text for the featured image")
    author: str | None = Field(None, description="Blog author name")
    tags: list[str] | None = Field(None, description="Blog tags")
    source_language: str | None = Field(
        None, min_length=2, max_length=5, description="Source language"
    )
    source_store: str | None = Field(
        None, min_length=2, max_length=10, description="Primary Shopify store"
    )
    target_stores: list[str] | None = Field(
        None,
        description="Additional Shopify stores that should receive translated copies",
    )
    shopify_blog_title: str | None = Field(
        None,
        description="Shopify blog container title used for publishing articles",
    )
    shopify_blog_handle: str | None = Field(
        None,
        description="Optional Shopify blog handle for the container",
    )
    is_published: bool | None = Field(None, description="Whether the blog should be published")
    translations: dict[str, BlogTranslation] | None = Field(
        None,
        description="Translated blog content keyed by language code",
    )
    sync_map: dict[str, BlogSyncReference] | None = Field(
        None,
        description="Shopify sync metadata keyed by store code",
    )


class BlogResponse(BlogBase):
    """Blog response model."""


class BlogsListResponse(BaseModel):
    """Blog list response model."""

    blogs: list[BlogResponse]
    total: int


class BlogTranslationRequest(BaseModel):
    """Request model for blog translation."""

    target_languages: list[str] = Field(
        ...,
        min_length=1,
        description="List of languages to translate the blog into",
    )


class BlogSyncRequest(BaseModel):
    """Request model for syncing a blog to Shopify stores."""

    store_codes: list[str] | None = Field(
        None,
        description=(
            "Stores that should receive the blog. Defaults to blog target stores + source store."
        ),
    )
    target_languages: list[str] | None = Field(
        None,
        description="Optional extra languages to generate before syncing",
    )
    blog_snapshot: BlogUpdate | None = Field(
        None,
        description="Optional freshly-saved blog data to use during sync",
    )
