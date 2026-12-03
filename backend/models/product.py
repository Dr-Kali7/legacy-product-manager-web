"""
Product Models and Schemas

This module contains Pydantic models for product management.
"""

import hashlib
import hmac
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from config.constants import (
    MAX_BASE64_SIZE_BYTES,
    MAX_IMAGES_PER_UPLOAD,
    MAX_SKU_LENGTH,
    MIN_SKU_LENGTH,
)
from config.settings import Settings
from utils.logging_config import get_logger

logger = get_logger(__name__)
settings = Settings()


def normalize_sku_list(values: list[str] | None) -> list[str]:
    """Normalize a list of SKU references."""
    if not values:
        return []

    normalized_values = []
    seen = set()
    for value in values:
        if not isinstance(value, str):
            continue
        normalized_value = value.strip()
        if normalized_value and normalized_value not in seen:
            seen.add(normalized_value)
            normalized_values.append(normalized_value)
    return normalized_values


def generate_skus(
    barcode: str | list[str] | None = None, sku: str | None = None
) -> tuple[str, list[str]]:
    """Generate skus."""

    hash_key1 = settings.SKU_HASH_KEY1
    hash_key2 = settings.SKU_HASH_KEY2
    if isinstance(barcode, list):
        barcode = barcode[0]
    if barcode:
        sku_generated = barcode + "demo"
    elif sku:
        sku_generated = sku
    else:
        raise ValueError("Barcode or SKU is required")

    def hash_with_key1(value: str) -> str:
        return hmac.new(hash_key1.encode(), value.encode(), hashlib.sha256).hexdigest()[:12]

    def hash_with_key2(value: str) -> str:
        return hmac.new(hash_key2.encode(), value.encode(), hashlib.sha256).hexdigest()[:12]

    hashed_skus = [
        hash_with_key1(sku_generated),
        hash_with_key2(sku_generated),
    ]
    return sku_generated, hashed_skus


def normalize_channel_entry_value(
    channel_value: bool | dict[str, bool | float | int | None] | int | float,
) -> dict[str, bool | float]:
    """Normalize a single product channel entry to enabled + min/max price."""
    if isinstance(channel_value, bool):
        return {
            "enabled": channel_value,
            "min_price": 0.0,
            "max_price": 1000.0,
        }
    if isinstance(channel_value, (int, float)):
        return {
            "enabled": bool(channel_value),
            "min_price": 0.0,
            "max_price": 1000.0,
        }
    if isinstance(channel_value, dict):
        return {
            "enabled": bool(channel_value.get("enabled", False)),
            "min_price": float(channel_value.get("min_price", 0) or 0),
            "max_price": float(channel_value.get("max_price", 1000) or 1000),
        }


class ProductChecklist(BaseModel):
    """Model for product checklist."""

    model_config = ConfigDict(from_attributes=True)
    images_count: bool = Field(False, description="Product has at least 7 images")
    image_quality: bool = Field(False, description="Image quality is optimal")
    metafields_count: bool = Field(False, description="Product has 4+ metafields")
    images_webp: bool = Field(False, description="Images are in WebP format")
    alt_text: bool = Field(False, description="Alt text filled for all images")
    sales_channels_management: bool = Field(False, description="")
    description: bool = Field(False, description="")
    batchcode: bool = Field(False, description="")
    logistics_image: bool = Field(False, description="Minimum 3 logistics images")
    category_bind: bool = Field(False, description="")
    is_dangerous: bool = Field(False, description="")
    dimensions: bool = Field(False, description="")
    image_name: bool = Field(False, description="")
    price_per_channel: bool = Field(False, description="")
    image_dimensions_1200x1200: bool = Field(False, description="")
    logistics_image_ecommerce_image: bool = Field(False, description="")


class ProductChecklistGroup(list[str]):
    LOGISTICS_FIELDS = [
        "batchcode",
        "logistics_image",
        "category_bind",
        "is_dangerous",
        "dimensions",
    ]
    SEO_FIELDS = [
        "images_count",
        "image_quality",
        "metafields_count",
        "images_webp",
        "alt_text",
        "description",
        "image_dimensions_1200x1200",
        "image_name",
    ]
    OTHER_FIELDS = [
        "sales_channels_management",
        "price_per_channel",
        "logistics_image_ecommerce_image",
    ]


class ProductEcommerceImage(BaseModel):
    """Model for product ecommerce image."""

    url: str = Field(..., description="Ecommerce image URL")
    alt_text: str | None = Field(None, description="Alt text for the image")
    shopify_media_ids: dict[str, str | None] | None = Field(
        default_factory=dict,
        description="Per-locale Shopify product media IDs for this Firebase image URL",
    )
    shopify_image_urls: dict[str, str | None] | None = Field(
        default_factory=dict,
        description="Per-locale Shopify CDN URLs for display/debugging; Firebase URL remains SoT",
    )


class ProductCertificate(BaseModel):
    """Model for product certificate or document."""

    name: str = Field(..., description="Certificate file name")
    url: str = Field(..., description="Certificate file URL")
    content_type: str = Field(..., description="Certificate file content type")


class ProductVariantItem(BaseModel):
    """Model for a single embedded product variant (e.g. one size of a perfume)."""

    sku: str = Field(
        ...,
        min_length=MIN_SKU_LENGTH,
        max_length=MAX_SKU_LENGTH,
        description="Variant-specific SKU",
    )
    value: str = Field(..., description="Option value shown to customers, e.g. '50ml'")
    measurement: str | None = Field(None, description="Variant-specific measurement, e.g. '50ml'")
    weight: float | None = Field(None, ge=0, description="Variant-specific weight in grams")
    barcode: str | None = Field(None, description="Variant-specific barcode")
    stock: int = Field(0, ge=0, description="Variant stock quantity")
    price_override: float | None = Field(
        None, ge=0, description="Overrides the product's pa/price for this variant when set"
    )
    images: list[ProductEcommerceImage | str] = Field(
        default_factory=list, description="Variant-specific ecommerce images"
    )
    source_sku: str | None = Field(
        None,
        description="Original standalone product SKU this variant was linked/copied from, if any",
    )
    shopify_variant_ids: dict[str, str] = Field(
        default_factory=dict, description="channel_id -> Shopify ProductVariant GID"
    )

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, v: str) -> str:
        """Validate variant SKU format."""
        if not re.match(r"^[a-zA-Z0-9_ -]+$", v):
            logger.warning(
                "Variant SKU can only contain letters, numbers, hyphens, underscores, and spaces"
            )
        return v.strip()

    @field_validator("images", mode="before")
    @classmethod
    def validate_images(
        cls, v: list[ProductEcommerceImage | str] | None
    ) -> list[ProductEcommerceImage]:
        """Validate variant images."""
        refined_images: list[ProductEcommerceImage] = []
        if not v:
            return refined_images
        for img in v:
            if isinstance(img, str):
                refined_images.append(ProductEcommerceImage(url=img.strip()))
            elif isinstance(img, ProductEcommerceImage):
                refined_images.append(img)
            elif isinstance(img, dict):
                # Raw JSON payloads land here as plain dicts (not yet coerced into
                # ProductEcommerceImage instances, since this validator runs in "before" mode).
                refined_images.append(ProductEcommerceImage(**img))
            else:
                raise ValueError(f"Invalid variant image: {img}")
        return refined_images


def validate_unique_product_variants(
    v: list[ProductVariantItem] | None,
) -> list[ProductVariantItem]:
    """Ensure variant SKUs and option values are unique within a product."""
    if not v:
        return []
    seen_skus: set[str] = set()
    seen_values: set[str] = set()
    for item in v:
        if item.sku in seen_skus:
            raise ValueError(f"Duplicate variant SKU: {item.sku}")
        seen_skus.add(item.sku)
        if item.value in seen_values:
            raise ValueError(f"Duplicate variant value: {item.value}")
        seen_values.add(item.value)
    return v


class ProductBase(BaseModel):
    """Base product model matching Firebase structure."""

    sku: str = Field(
        ...,
        min_length=MIN_SKU_LENGTH,
        max_length=MAX_SKU_LENGTH,
        description="Product SKU",
    )

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, v: str) -> str:
        """Validate SKU format."""
        if not re.match(r"^[a-zA-Z0-9_ -]+$", v):
            logger.warning(
                "SKU can only contain letters, numbers, hyphens, underscores, and spaces"
            )
        return v.strip()

    hashed_skus: list[str] = Field(default_factory=list, description="Hashed SKUs")

    @field_validator("hashed_skus")
    @classmethod
    def validate_hashed_skus(cls, v: list[str]) -> list[str]:
        """Validate/refine hashed SKUs."""
        return [sku[:12] for sku in v]

    variant_skus: list[str] = Field(
        default_factory=list,
        description="Related variant product SKUs",
    )

    @field_validator("variant_skus")
    @classmethod
    def validate_variant_skus(cls, v: list[str] | None) -> list[str]:
        """Normalize related variant SKUs."""
        return normalize_sku_list(v)

    has_variants: bool = Field(
        False, description="Whether this product uses embedded size/option variants"
    )
    variant_option_name: str | None = Field(
        None, description="Variant option label shown to customers, e.g. 'Size'"
    )
    product_variants: list[ProductVariantItem] = Field(
        default_factory=list,
        description="Embedded product variants (per-size SKU, barcode, stock, price, images)",
    )
    variant_sku_index: list[str] = Field(
        default_factory=list,
        description="Denormalized product_variants[].sku, kept in sync server-side for "
        "Firestore array-contains lookups",
    )
    variant_barcode_index: list[str] = Field(
        default_factory=list,
        description="Denormalized product_variants[].barcode, kept in sync server-side for "
        "Firestore array-contains lookups",
    )
    merged_into_sku: str | None = Field(
        None,
        description="If set, this product has been linked as a variant into another product's "
        "product_variants (breadcrumb for future cleanup; the original product is kept as-is)",
    )
    merged_into_title: str | None = Field(
        None,
        description="Title of the product referenced by merged_into_sku, captured at link time "
        "for display (may go stale if that product is later renamed)",
    )
    family_id: str | None = Field(
        None,
        description="Firestore id of the product_families record this product is a variant "
        "member of, if any",
    )
    is_family: bool = Field(
        False,
        description="True only on a synthetic list row standing in for a product_families "
        "record; never stored, computed when the product list collapses family members",
    )
    family_member_count: int | None = Field(
        None, description="Number of members in the family, set only on a synthetic family row"
    )
    is_mesh_family: bool = Field(
        False,
        description="True on a synthetic host row derived live from mesh-linked product_variants "
        "(has_variants) that has no product_families record yet; never stored",
    )
    primary_sku: str | None = Field(
        None,
        description="Canonical member SKU of a synthetic mesh host row, used to materialize a "
        "product_families record on demand when the host is opened",
    )
    family_member_skus: list[str] = Field(
        default_factory=list,
        description="Member SKUs of a synthetic mesh host row, passed to the combine endpoint "
        "when the host is opened; set only on a synthetic mesh row",
    )

    @field_validator("product_variants")
    @classmethod
    def validate_product_variants(
        cls, v: list[ProductVariantItem] | None
    ) -> list[ProductVariantItem]:
        """Ensure variant SKUs and option values are unique within the product."""
        return validate_unique_product_variants(v)

    title: str | None = Field(None, description="Product title")
    title_MKTP_variants: list[str] | None = Field(None, description="Marketplace title variants")
    brand: str | None = Field(None, description="Product brand")
    categorie: str | None = Field(None, description="Product category")
    category_id: str | None = Field(None, description="Product taxonomy category ID")
    category_title: str | None = Field(None, description="Product taxonomy category title")
    pa: str | float | None = Field(None, description="Product price")
    is_dangerous: bool = Field(False, description="Whether product is dangerous")
    is_dropshipping: bool = Field(False, description="Whether product is dropshipping")
    is_clearance: bool = Field(False, description="Whether product is in clearance")
    stock: int = Field(0, ge=0, description="Stock quantity")
    weight: float | None = Field(None, ge=0, description="Product weight in grams")
    length: float | None = Field(None, ge=0, description="Product length")
    width: float | None = Field(None, ge=0, description="Product width")
    height: float | None = Field(None, ge=0, description="Product height")
    measurement: str | None = Field(None, description="Product measurement")
    path_img: str | None = Field(None, description="Local image path")
    picture_url: str | None = Field(None, description="External image URL")
    all_images: list[str] | None = Field(default_factory=list, description="All Shopify image URLs")
    ecommerce_images: list[ProductEcommerceImage | str] | None = Field(
        default_factory=list, description="Additional e-commerce image URLs"
    )
    certificates: list[ProductCertificate] | None = Field(
        default_factory=list, description="Product certificates and supporting documents"
    )

    @field_validator("ecommerce_images")
    @classmethod
    def validate_ecommerce_images(
        cls, v: list[ProductEcommerceImage | str]
    ) -> list[ProductEcommerceImage]:
        """Validate ecommerce images."""
        refined_images = []
        if isinstance(v, str):
            refined_images = [ProductEcommerceImage(url=v)]
        elif isinstance(v, list):
            for img in v:
                if isinstance(img, str):
                    refined_images.append(ProductEcommerceImage(url=img.strip()))
                elif isinstance(img, ProductEcommerceImage):
                    refined_images.append(img)
                else:
                    raise ValueError(f"Invalid ecommerce image: {img}")
        return refined_images

    real_img_link: list[str] | None = Field(
        default_factory=list, description="Logistics image links"
    )
    barcode: list[str] = Field(default_factory=list, description="List of barcodes")
    batchcode: str | None = Field("", description="Batch code")
    metafields: dict[str, str | dict] | None = Field(default_factory=dict, description="Metafields")

    @field_validator("metafields")
    @classmethod
    def validate_metafields(
        cls, input_metafields: dict[str, str | dict[str, Any]] | None
    ) -> dict[str, str]:
        """Validate metafields."""
        if input_metafields is None:
            return {}
        return_metafields = {}
        for k, v in input_metafields.items():
            if isinstance(v, dict):
                return_metafields[k] = str(v.get("default_value", v.get("value", "")) or "")
            else:
                return_metafields[k] = str(v or "")
        return return_metafields

    shopify_eav: dict[str, Any] | None = Field(
        default=None,
        description="Per-locale Shopify EAV sync metadata (e.g. entry GIDs, last link result)",
    )
    datacha: dict[str, str | None] = Field(default_factory=dict, description="Date changes")
    pckg_contenance: dict[str, Any] | None | str = Field(
        default_factory=dict, description="Package content"
    )
    desc_shopify: str | None = Field(None, description="Plain text description")
    desc_html: str | None = Field(None, description="HTML description")
    channels: dict[str, dict[str, bool | float]] = Field(
        default_factory=dict,
        description="Channel availability: channel_name -> enabled, min_price, max_price",
    )
    channel_images: dict[str, list[str]] | None = Field(
        default=None,
        description="Per-channel image overrides: channel_name -> list of ecommerce_image URLs. "
        "Null or empty = use all images.",
    )
    checklist: ProductChecklist | None = Field(None, description="Product checklist")

    @field_validator("channels", mode="before")
    @classmethod
    def validate_channels(
        cls, v: dict[str, bool | dict[str, bool | float | int | None] | int | float] | None
    ) -> dict[str, dict[str, bool | float]]:
        """Validate channels."""
        if v is None:
            return {}

        refined_channels: dict[str, Any] = {}
        for channel_name, channel_value in v.items():
            refined_channels[channel_name] = normalize_channel_entry_value(channel_value)
        return refined_channels

    def validate_checklist(self) -> ProductChecklist:
        """Validate product checklist."""
        if not self.checklist:
            self.checklist = ProductChecklist()
        if isinstance(self.ecommerce_images, list) and isinstance(self.real_img_link, list):
            self.checklist.images_count = len(self.ecommerce_images) + len(self.real_img_link) >= 7
        else:
            self.checklist.images_count = False
        self.checklist.metafields_count = len(self.metafields or {}) >= 4
        self.checklist.images_webp = (
            all(img.url.split("?")[0].endswith(".webp") for img in self.ecommerce_images)  # type: ignore
            if isinstance(self.ecommerce_images, list) and bool(self.ecommerce_images)
            else False
        )
        self.checklist.alt_text = (
            all(
                img.alt_text
                for img in self.ecommerce_images
                if isinstance(img, ProductEcommerceImage)
            )
            if isinstance(self.ecommerce_images, list) and bool(self.ecommerce_images)
            else False
        )
        self.checklist.batchcode = bool(self.batchcode)
        self.checklist.logistics_image = (
            self.real_img_link is not None and len(self.real_img_link) >= 3
        )
        # self.checklist.image_dimensions_1200x1200 = all(
        #     img.width >= 1200 and img.height >= 1200 for img in self.real_img_link
        # )
        return self.checklist


class ProductCreate(BaseModel):
    """Model for creating a new product."""

    sku: str | None = None
    hashed_skus: list[str] | None = []
    weight: float | None = Field(None, ge=0, description="Product weight in grams")
    length: float | None = Field(None, ge=0, description="Product length")
    width: float | None = Field(None, ge=0, description="Product width")
    height: float | None = Field(None, ge=0, description="Product height")
    measurement: str | None = Field(None, description="Product measurement")
    real_img_link: list[str] | None = []
    variant_skus: list[str] | None = []
    barcode: list[str] | str = Field(..., description="List of barcodes or a barcode")

    @field_validator("barcode")
    @classmethod
    def validate_barcode(cls, v: list[str] | str) -> list[str]:
        """Validate barcode."""
        if isinstance(v, str):
            return [v]
        return v

    @field_validator("variant_skus")
    @classmethod
    def validate_variant_skus(cls, v: list[str] | None) -> list[str]:
        """Normalize related variant SKUs."""
        return normalize_sku_list(v)

    def fill_skus(self) -> None:
        """Fill skus."""
        sku, hashed_skus = generate_skus(barcode=self.barcode[0])
        self.sku = sku
        self.hashed_skus = hashed_skus


class ProductUpdate(BaseModel):
    """Model for updating product information."""

    sku: str | None = None
    title: str | None = None
    title_languages: dict[str, str | None] | None = None
    title_MKTP_variants: list[str] | None = Field(None, max_length=5)
    title_MKTP_variants_languages: dict[str, list[str] | None] | None = None
    brand: str | None = None
    categorie: str | None = None
    category_id: str | None = None
    category_title: str | None = None
    pa: str | float | None = None
    is_dangerous: bool | None = None
    is_dropshipping: bool | None = None
    is_clearance: bool | None = None
    stock: int | None = Field(None, ge=0)
    weight: float | None = Field(None, ge=0)
    length: float | None = Field(None, ge=0)
    width: float | None = Field(None, ge=0)
    height: float | None = Field(None, ge=0)
    measurement: str | None = None
    variant_skus: list[str] | None = None
    has_variants: bool | None = None
    variant_option_name: str | None = None
    product_variants: list[ProductVariantItem] | None = None
    merged_into_sku: str | None = None
    merged_into_title: str | None = None
    family_id: str | None = None
    picture_url: str | None = None
    all_images: list[str] | None = None
    ecommerce_images: list[ProductEcommerceImage | str] | None = None
    real_img_link: list[str] | None = None
    certificates: list[ProductCertificate] | None = None
    barcode: list[str] | None = None
    batchcode: str | None = ""
    metafields: dict[str, str] | None = dict()
    datacha: dict[str, str] | None = None
    pckg_contenance: dict[str, Any] | None = None
    desc_shopify: str | None = None
    desc_shopify_languages: dict[str, str | None] | None = None
    desc_html_languages: dict[str, str | None] | None = None
    desc_html: str | None = None
    channels: dict[str, dict[str, bool | float]] | None = None
    lang: str = "en"
    channel_images: dict[str, list[str]] | None = None
    checklist: ProductChecklist | None = None

    @field_validator("channels", mode="before")
    @classmethod
    def validate_channels(
        cls, v: dict[str, bool | dict[str, bool | float | int | None] | int | float] | None
    ) -> dict[str, dict[str, bool | float]] | None:
        """Normalize update payload channels to the current dict schema."""
        if v is None:
            return None
        if not isinstance(v, dict):
            raise ValueError("Invalid channels payload")

        refined_channels: dict[str, dict[str, bool | float]] = {}
        for channel_name, channel_value in v.items():
            refined_channels[channel_name] = normalize_channel_entry_value(channel_value)
        return refined_channels

    @field_validator("variant_skus")
    @classmethod
    def validate_variant_skus(cls, v: list[str] | None) -> list[str]:
        """Normalize related variant SKUs."""
        return normalize_sku_list(v)

    @field_validator("product_variants")
    @classmethod
    def validate_product_variants(
        cls, v: list[ProductVariantItem] | None
    ) -> list[ProductVariantItem] | None:
        """Ensure variant SKUs and option values are unique within the product."""
        if v is None:
            return None
        return validate_unique_product_variants(v)

    def validate_checklist(self) -> ProductChecklist:
        """Validate product checklist."""
        if not self.checklist:
            self.checklist = ProductChecklist()
        self.checklist.images_count = (
            len(self.ecommerce_images) >= 7 if self.ecommerce_images else False
        )
        self.checklist.metafields_count = (
            len(self.metafields or {}) >= 4 if self.metafields else False
        )
        self.checklist.images_webp = (
            isinstance(self.ecommerce_images, list)
            and bool(self.ecommerce_images)
            and all(
                img.url.split("?")[0].endswith(".webp")
                for img in self.ecommerce_images
                if isinstance(img, ProductEcommerceImage)
            )
        )
        self.checklist.alt_text = (
            isinstance(self.ecommerce_images, list)
            and bool(self.ecommerce_images)
            and all(
                img.alt_text
                for img in self.ecommerce_images
                if isinstance(img, ProductEcommerceImage)
            )
        )
        return self.checklist


class Product(ProductBase):
    """Product model for API responses."""

    model_config = ConfigDict(from_attributes=True)


class ProductList(BaseModel):
    """Model for product list response."""

    products: list[Product]
    total: int
    page: int
    per_page: int
    filters: dict[str, Any] = {}


class ProductFilter(BaseModel):
    """Model for product filtering."""

    search: str | None = None
    brand: str | None = None
    categorie: str | None = None
    category_id: str | None = None
    category_title: str | None = None
    is_dangerous: bool | None = None
    is_dropshipping: bool | None = None
    is_clearance: bool | None = None
    stock_level: Literal["in_stock", "low_stock", "out_of_stock"] | None = None
    barcode: str | None = None
    page: int = 1
    per_page: int = 20
    sort_by: str = "sku"
    sort_order: str = "asc"


class ProductBulkUpdate(BaseModel):
    """Model for bulk product updates."""

    product_skus: list[str]
    updates: ProductUpdate


class ProductBulkDelete(BaseModel):
    """Model for bulk product deletion."""

    product_skus: list[str]


class ProductImport(BaseModel):
    """Model for product import."""

    file_url: str
    format: str = "json"
    options: dict[str, Any] = {}


class ProductExport(BaseModel):
    """Model for product export."""

    format: str = "json"
    filters: ProductFilter | None = None
    fields: list[str] = []


class ProductEnhancementResponse(BaseModel):
    """Response model for product description enhancement."""

    sku: str
    original_description: str
    enhanced_description: str
    key_features: list[str] = Field(default_factory=list)
    marketing_highlights: list[str] = Field(default_factory=list)
    improvements_made: list[str] = Field(default_factory=list)
    enhancement_successful: bool
    enhancement_applied: bool
    error: str | None = None


class ProductTranslationResponse(BaseModel):
    """Response model for product translation."""

    sku: str
    translated_title: str
    translated_title_MKTP_variants: list[str]
    translated_shopify_description: str
    translated_html_description: str


class TranslationTaskResponse(BaseModel):
    """Response model for translation task creation."""

    message: str
    status: str
    task_id: str
    task_details: dict[str, Any]


class TranslationStatusResponse(BaseModel):
    """Response model for translation task status."""

    task_id: str
    status: str
    progress: int
    message: str
    details: dict[str, Any]


class BarcodeUpdateResponse(BaseModel):
    """Response model for barcode update."""

    sku: str
    barcodes: list[str]
    message: str


class CategoryBindResponse(BaseModel):
    """Response model for category binding."""

    sku: str
    category_id: str
    category_path: str
    message: str


class CategoryValidationResponse(BaseModel):
    """Response model for category validation."""

    valid: bool
    category_id: str
    category_path: str | None = None
    message: str | None = None


class BarcodeSearchResponse(BaseModel):
    """Response model for barcode search."""

    products: list[Product]
    count: int
    barcode: str


class BarcodeDuplicateCheckResponse(BaseModel):
    """Response model for barcode duplicate check."""

    barcode: str
    exists: bool
    product_sku: str | None = None
    message: str


class CategoriesResponse(BaseModel):
    """Response model for categories list."""

    categories: list[dict[str, str]]
    total_categories: int


class ImageUploadResponse(BaseModel):
    """Response model for image upload."""

    sku: str
    uploaded_url: str | None = None
    uploaded_urls: list[str] | None = None
    uploaded_count: int | None = None
    total_count: int | None = None
    message: str


class ImageDeleteResponse(BaseModel):
    """Response model for image deletion."""

    sku: str
    deleted_count: int
    message: str


class ProductDashboardResponse(BaseModel):
    """Response model for product dashboard."""

    total: int
    low_stock: int
    out_of_stock: int


class ImageUploadRequest(BaseModel):
    """Model for single image upload request."""

    image: str = Field(
        ..., description="Base64-encoded image string (optionally with data URL prefix)"
    )

    @field_validator("image")
    @classmethod
    def validate_image(cls, v: str) -> str:
        """Validate base64 image format and size."""
        if not v or not isinstance(v, str):
            raise ValueError("Image is required and must be a string")

        if len(v) > MAX_BASE64_SIZE_BYTES:
            max_mb = MAX_BASE64_SIZE_BYTES / (1024 * 1024)
            raise ValueError(f"Image size exceeds maximum allowed size of {max_mb:.1f} MB")

        if v.startswith("data:"):
            if "base64," not in v:
                raise ValueError(
                    "Invalid data URL format. Expected format: data:image/type;base64,..."
                )
        elif not v:
            raise ValueError("Image data cannot be empty")

        return v


class ImageGalleryUploadRequest(BaseModel):
    """Model for gallery image upload request."""

    images: list[str] = Field(..., description="List of base64-encoded image strings")

    @field_validator("images")
    @classmethod
    def validate_images(cls, v: list[str]) -> list[str]:
        """Validate gallery images."""
        if not v or not isinstance(v, list):
            raise ValueError("Images must be a non-empty list")

        if len(v) == 0:
            raise ValueError("At least one image is required")

        if len(v) > MAX_IMAGES_PER_UPLOAD:
            raise ValueError(f"Maximum {MAX_IMAGES_PER_UPLOAD} images allowed per upload")

        for idx, img in enumerate(v):
            if not img or not isinstance(img, str):
                raise ValueError(f"Image at index {idx} is required and must be a string")

            if len(img) > MAX_BASE64_SIZE_BYTES:
                raise ValueError(f"Image at index {idx} exceeds maximum allowed size")

        return v


class ImageDeleteRequest(BaseModel):
    """Model for image deletion request."""

    image_urls: list[str] = Field(..., description="List of image URLs to delete")

    @field_validator("image_urls")
    @classmethod
    def validate_image_urls(cls, v: list[str]) -> list[str]:
        """Validate image URLs."""
        if not v or not isinstance(v, list):
            raise ValueError("image_urls must be a list")

        if len(v) == 0:
            raise ValueError("At least one image URL is required")

        url_pattern = re.compile(r"^https?://.*", re.IGNORECASE)

        for idx, url in enumerate(v):
            if not url or not isinstance(url, str):
                raise ValueError(f"URL at index {idx} must be a non-empty string")
            if not url_pattern.match(url.strip()):
                raise ValueError(f"Invalid URL format at index {idx}: {url}")

        return v


class ProductCertificateUploadItemRequest(BaseModel):
    """Model for a single certificate upload item."""

    filename: str = Field(..., description="Original file name")
    file_data: str = Field(..., description="Base64-encoded file data")
    content_type: str = Field(..., description="File content type")
    display_name: str | None = Field(
        default=None,
        description="Optional custom certificate name shown in the UI",
    )

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str | None) -> str | None:
        """Normalize optional custom certificate display name."""
        if value is None:
            return None
        normalized_value = value.strip()
        if not normalized_value:
            return None
        return normalized_value[:120]


class ProductCertificateUploadRequest(BaseModel):
    """Model for product certificate upload request."""

    files: list[ProductCertificateUploadItemRequest] = Field(
        ..., description="List of certificate files to upload"
    )


class ProductCertificateDeleteRequest(BaseModel):
    """Model for deleting certificate files."""

    file_urls: list[str] = Field(..., description="List of certificate file URLs to delete")


class ProductCertificateUploadResponse(BaseModel):
    """Response model for certificate upload."""

    sku: str
    uploaded_files: list[ProductCertificate]
    uploaded_count: int
    total_count: int
    message: str


class ProductCertificateDeleteResponse(BaseModel):
    """Response model for certificate deletion."""

    sku: str
    deleted_count: int
    message: str


class ShopifyMetafield(BaseModel):
    """Model for Shopify metafield."""

    key: str
    value: str
    type: str | None = "multi_line_text_field"
    namespace: str | None = "custom"


class ShopifyMetafields(BaseModel):
    """Model for Shopify metafields."""

    nodes: list[ShopifyMetafield] | None = None


class ShopifyVariantSkus(BaseModel):
    """Model for Shopify variants."""

    nodes: list[dict]


class ShopifyProduct(BaseModel):
    """Model for Shopify product."""

    id: str
    title: str
    metafields: ShopifyMetafields | None = None
    variants: ShopifyVariantSkus


class ShopifyProductVariant(BaseModel):
    """Model for Shopify variant."""

    id: str
    sku: str
    title: str
    barcode: str | None = None
    price: str
    inventoryQuantity: int
    inventory_item_id: str | None = None
    product: ShopifyProduct


class ShopifyMetafieldCreate(BaseModel):
    """Model for Shopify metafield creation."""

    namespace: str = "custom"
    type: str = "multi_line_text_field"
    key: str
    value: str


class ShopifyProductCreateOption(BaseModel):
    """Model for Shopify product create option."""

    name: str
    values: list[dict[str, str]]


class ShopifyProductCreate(BaseModel):
    """Model for Shopify product create."""

    title: str
    descriptionHtml: str = ""
    status: str = "DRAFT"
    vendor: str | None = None
    category: str | None = None
    productOptions: list[ShopifyProductCreateOption]
    metafields: list[ShopifyMetafieldCreate]


class ShopifyProductVariantCreate(BaseModel):
    """Model for Shopify product variant create. Usable later."""

    sku: str
    price: str
    barcode: str
    optionValues: list[dict[str, str]]

    @field_validator("price", mode="before")
    @classmethod
    def strip_required_text(cls, v: str | float | int) -> str:
        return str(v)


class ShopifyProductVariantUpdate(BaseModel):
    """Model for Shopify product variant update."""

    id: str
    barcode: str | None = None
    price: str | None = None
    inventoryQuantity: int | None = None
    inventoryItem: dict[str, str] | None = None

    @field_validator("price", mode="before")
    @classmethod
    def strip_required_text(cls, v: str | float | int) -> str:
        return str(v)


class ShopifyVariantUpdateResponse(BaseModel):
    """Model for Shopify variant update response."""

    product_id: str
    variants: list[ShopifyProductVariant]


class ShopifyProductCreateRequest(BaseModel):
    """Model for Shopify product creation request."""

    price: str
    optionValues: list[dict[str, str]]
    product_create: ShopifyProductCreate


class ShopifyProductUpdateRequest(BaseModel):
    """Model for Shopify product update request."""

    product_id: str
    title: str | None = None
    status: str | None = None
    description_html: str | None = None
    vendor: str | None = None
    category: str | None = None
    metafields: list[ShopifyMetafield] | None = None
    category_attributes_metaobject_gids: list[str] | None = Field(
        default=None,
        description="If set, updates product custom.category_attributes list.metaobject_reference",
    )


class PushChannelRequest(BaseModel):
    """Optional request body for the push-to-channel endpoint."""

    channel_image_urls: list[str] | None = Field(
        default=None,
        description="If provided, overrides the channel_images stored in Firebase for this push",
    )


class PushFamilyChannelRequest(BaseModel):
    """Request body for pushing a product plus selected connected variants as one host."""

    member_skus: list[str] = Field(
        default_factory=list,
        description="SKUs of connected products to combine with this one into a single "
        "Shopify product with native variants",
    )
    member_image_urls: dict[str, list[str]] | None = Field(
        default=None,
        description="Optional sku -> chosen ecommerce image URLs (a variant can carry more "
        "than one image), overriding the default (first image only) for that member",
    )


class VariantModel(BaseModel):
    """
    Snapshot of a Shopify ProductVariant with identifiers needed for later inventory updates.
    Inventory updates will typically require:
      - inventory_item_id
      - location_id
    """

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., description="Shopify GID for ProductVariant")
    product_id: str | None = Field(None, description="Shopify GID for Product")
    inventory_item_id: str | None = Field(
        None, description="Shopify GID for InventoryItem (needed for inventory mutations)"
    )

    sku: str | None = None
    barcode: str | None = None
    title: str | None = None
    display_name: str | None = None

    tracked: bool | None = Field(
        None, description="Whether inventory is tracked for this inventory item"
    )

    price: str | None = None
    compare_at_price: str | None = None

    selected_options: dict[str, str] = Field(default_factory=dict)
    desired_available_quantity: int | None = None

    raw: dict[str, Any] | None = Field(default=None, description="Original GraphQL node payload")

    @classmethod
    def from_graphql_node(cls, node: dict[str, Any], *, keep_raw: bool = False) -> "VariantModel":
        """
        Build from a Shopify GraphQL ProductVariant node (as dict).
        """
        inventory_item = node.get("inventoryItem") or {}
        product = node.get("product") or {}

        opts: dict[str, str] = {}
        for o in node.get("selectedOptions") or []:
            name = o.get("name")
            value = o.get("value")
            if name and value is not None:
                opts[str(name)] = str(value)

        return cls(
            id=node["id"],
            product_id=product.get("id"),
            inventory_item_id=inventory_item.get("id"),
            sku=node.get("sku"),
            barcode=node.get("barcode"),
            title=node.get("title"),
            display_name=node.get("displayName") or node.get("display_name"),
            tracked=inventory_item.get("tracked"),
            price=node.get("price"),
            compare_at_price=node.get("compareAtPrice"),
            selected_options=opts,
            raw=node if keep_raw else None,
        )

    def require_inventory_item_id(self) -> str:
        """
        Convenience: raise early if the variant can't be inventory-updated.
        """
        if not self.inventory_item_id:
            raise ValueError(
                f"Variant {self.id} has no inventory_item_id. "
                "It may be a non-inventory-tracked variant or missing inventoryItem in the query."
            )
        return self.inventory_item_id
