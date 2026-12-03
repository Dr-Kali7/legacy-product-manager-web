"""
External access API endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from auth.external_access import get_current_external_access_key
from auth.jwt import get_current_super_admin_user
from models.external_access import (
    ExternalAccessApiKeyCreate,
    ExternalAccessApiKeyCreateResponse,
    ExternalAccessApiKeyResponse,
    ExternalAccessApiKeysResponse,
    ExternalAccessApiKeyUpdate,
    ExternalAccessFieldDefinition,
    ExternalAccessFieldsResponse,
    ExternalAccessHealthResponse,
    ExternalAccessLookupItemsResponse,
    ExternalAccessProduct,
    ExternalAccessProductsResponse,
)
from models.responses import MessageResponse
from models.user import User
from services.external_access_docs_service import (
    DOCS_PAGE_ORDER,
    build_external_access_docs_html,
    build_external_access_openapi,
)
from services.external_access_service import external_access_service
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.get("/openapi.json", include_in_schema=False)
async def get_external_access_openapi(request: Request) -> JSONResponse:
    """Return a dedicated OpenAPI schema for the partner-facing external access API."""
    return JSONResponse(build_external_access_openapi(request))


@router.get("/reference", include_in_schema=False)
async def get_external_access_reference() -> HTMLResponse:
    """Return Swagger UI for the partner-facing external access API."""
    return get_swagger_ui_html(
        openapi_url="/api/external-access/openapi.json",
        title="Product API Reference",
    )


@router.get("/docs", include_in_schema=False)
async def get_external_access_docs(request: Request) -> HTMLResponse:
    """Return a polished browser-friendly documentation page for partners."""
    return HTMLResponse(build_external_access_docs_html(request, "overview"))


@router.get("/docs/{page_slug}", include_in_schema=False)
async def get_external_access_docs_page(request: Request, page_slug: str) -> HTMLResponse:
    """Return a specific section page for the browser-friendly partner docs."""
    if page_slug not in DOCS_PAGE_ORDER:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Docs page not found")
    return HTMLResponse(build_external_access_docs_html(request, page_slug))


@router.get(
    "/health",
    response_model=ExternalAccessHealthResponse,
    summary="Heartbeat",
    description="Simple health endpoint for partner integration monitoring.",
)
async def get_external_access_health() -> ExternalAccessHealthResponse:
    """Return a basic health payload for partner integrations."""
    return ExternalAccessHealthResponse(
        status="ok",
        service="external-access",
        version="1.0.0",
    )


@router.get(
    "/fields",
    response_model=ExternalAccessFieldsResponse,
    summary="Allowed fields",
    description="Return the exact product fields exposed by the external access feed.",
)
async def get_external_access_fields() -> ExternalAccessFieldsResponse:
    """Return the exact allowed product fields for partner consumers."""
    return ExternalAccessFieldsResponse(
        fields=[
            ExternalAccessFieldDefinition(
                field="title",
                label="Title",
                description="Product title.",
            ),
            ExternalAccessFieldDefinition(
                field="barcode",
                label="Barcode",
                description="Primary product barcode.",
            ),
            ExternalAccessFieldDefinition(
                field="sku",
                label="SKU",
                description="Stable product SKU.",
            ),
            ExternalAccessFieldDefinition(
                field="ecommerce_image",
                label="E-Commerce Image",
                description="Best available e-commerce image URL.",
            ),
            ExternalAccessFieldDefinition(
                field="stock",
                label="Stock",
                description="Current available stock quantity.",
            ),
            ExternalAccessFieldDefinition(
                field="brand",
                label="Brand",
                description="Product brand.",
            ),
            ExternalAccessFieldDefinition(
                field="category",
                label="Category",
                description="Product category name.",
            ),
            ExternalAccessFieldDefinition(
                field="measurement",
                label="Measurement",
                description="Measurement string such as 100ml.",
            ),
            ExternalAccessFieldDefinition(
                field="dimensions.weight",
                label="Weight",
                description="Product weight dimension.",
            ),
            ExternalAccessFieldDefinition(
                field="dimensions.length",
                label="Length",
                description="Product length dimension.",
            ),
            ExternalAccessFieldDefinition(
                field="dimensions.width",
                label="Width",
                description="Product width dimension.",
            ),
            ExternalAccessFieldDefinition(
                field="dimensions.height",
                label="Height",
                description="Product height dimension.",
            ),
        ]
    )


@router.get(
    "/brands",
    response_model=ExternalAccessLookupItemsResponse,
    summary="List brands",
    description="Return unique brands available in the approved partner feed.",
)
async def get_external_access_brands(
    _: ExternalAccessApiKeyResponse = Depends(get_current_external_access_key),
) -> ExternalAccessLookupItemsResponse:
    """Return unique approved brands."""
    return ExternalAccessLookupItemsResponse(items=external_access_service.get_unique_brands())


@router.get(
    "/categories",
    response_model=ExternalAccessLookupItemsResponse,
    summary="List categories",
    description="Return unique categories available in the approved partner feed.",
)
async def get_external_access_categories(
    _: ExternalAccessApiKeyResponse = Depends(get_current_external_access_key),
) -> ExternalAccessLookupItemsResponse:
    """Return unique approved categories."""
    return ExternalAccessLookupItemsResponse(items=external_access_service.get_unique_categories())


@router.get(
    "/products",
    response_model=ExternalAccessProductsResponse,
    summary="List products",
    description="Return a paginated partner product feed with approved fields only.",
)
async def get_external_access_products(
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(100, ge=1, le=500, description="Items per page"),
    barcode: str | None = Query(None, description="Exact primary barcode filter"),
    brand: str | None = Query(None, description="Exact brand filter"),
    category: str | None = Query(None, description="Exact category filter"),
    _: ExternalAccessApiKeyResponse = Depends(get_current_external_access_key),
) -> ExternalAccessProductsResponse:
    """Return the filtered external access product feed."""
    return external_access_service.get_products(
        page=page,
        per_page=per_page,
        barcode=barcode,
        brand=brand,
        category=category,
    )


@router.get(
    "/products/by-barcode/{barcode}",
    response_model=ExternalAccessProduct,
    summary="Get product by barcode",
    description="Return one approved product payload by primary barcode.",
)
async def get_external_access_product_by_barcode(
    barcode: str,
    _: ExternalAccessApiKeyResponse = Depends(get_current_external_access_key),
) -> ExternalAccessProduct:
    """Return one filtered product by primary barcode."""
    product = external_access_service.get_product_by_barcode(barcode)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return product


@router.get(
    "/products/{sku}",
    response_model=ExternalAccessProduct,
    summary="Get product by SKU",
    description="Return one approved product payload by SKU.",
)
async def get_external_access_product(
    sku: str,
    _: ExternalAccessApiKeyResponse = Depends(get_current_external_access_key),
) -> ExternalAccessProduct:
    """Return one filtered product by SKU."""
    product = external_access_service.get_product(sku)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return product


@router.get("/keys", response_model=ExternalAccessApiKeysResponse)
async def get_external_access_keys(
    current_user: User = Depends(get_current_super_admin_user),
) -> ExternalAccessApiKeysResponse:
    """Return all external access API keys for admin users."""
    logger.info(f"Listing external access keys for super admin {current_user.email}")
    return ExternalAccessApiKeysResponse(keys=external_access_service.list_keys())


@router.post(
    "/keys", response_model=ExternalAccessApiKeyCreateResponse, status_code=status.HTTP_201_CREATED
)
async def create_external_access_key(
    payload: ExternalAccessApiKeyCreate,
    current_user: User = Depends(get_current_super_admin_user),
) -> ExternalAccessApiKeyCreateResponse:
    """Create a new external access API key."""
    logger.info(
        "Creating external access key for %s by super admin %s",
        payload.api_key_name,
        current_user.email,
    )
    return external_access_service.create_key(
        api_key_name=payload.api_key_name,
        notes=payload.notes,
    )


@router.put("/keys/{key_id}", response_model=ExternalAccessApiKeyResponse)
async def update_external_access_key(
    key_id: str,
    payload: ExternalAccessApiKeyUpdate,
    current_user: User = Depends(get_current_super_admin_user),
) -> ExternalAccessApiKeyResponse:
    """Update an external access API key."""
    updated_key = external_access_service.update_key(key_id, payload)
    if not updated_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    logger.info(f"Updated external access key {key_id} by super admin {current_user.email}")
    return updated_key


@router.delete("/keys/{key_id}", response_model=MessageResponse)
async def delete_external_access_key(
    key_id: str,
    current_user: User = Depends(get_current_super_admin_user),
) -> MessageResponse:
    """Delete an external access API key."""
    deleted = external_access_service.delete_key(key_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    logger.info(f"Deleted external access key {key_id} by super admin {current_user.email}")
    return MessageResponse(message="External access API key deleted successfully")


@router.post("/keys/{key_id}/recreate", response_model=ExternalAccessApiKeyCreateResponse)
async def recreate_external_access_key(
    key_id: str,
    current_user: User = Depends(get_current_super_admin_user),
) -> ExternalAccessApiKeyCreateResponse:
    """Recreate an external access API key."""
    recreated_key = external_access_service.recreate_key(key_id)
    if not recreated_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    logger.info(f"Recreated external access key {key_id} by super admin {current_user.email}")
    return recreated_key
