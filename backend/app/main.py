"""
Product Manager Web Application - Main FastAPI App

This module serves as the main entry point for the Product Manager web application.
It initializes the FastAPI application with all necessary middleware and routes.
"""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api import (
    auth,
    blogs,
    brands,
    categories,
    channels,
    config,
    external_access,
    images,
    metafields,
    packs,
    product_families,
    products,
    settings,
    users,
)
from config.settings import settings as app_settings
from services.ai_image_batch_service import ai_image_batch_service
from services.database import db_manager
from services.user_service import user_service
from utils.error_handlers import (
    generic_exception_handler,
    http_exception_handler,
    product_manager_exception_handler,
    validation_exception_handler,
)
from utils.exceptions import ProductManagerException
from utils.logging_config import get_logger, setup_logging
from utils.request_context import RequestContextMiddleware

load_dotenv()

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan context manager."""
    logger.info("Starting Product Manager Web Application")

    try:
        logger.info("Validating configuration...")
        try:
            app_settings.validate()
            logger.info("Configuration validated successfully")
        except ValueError as e:
            logger.error(f"Configuration validation failed: {e}")
            raise

        logger.info("Initializing database...")
        db_manager.initialize_database()
        logger.info("Database initialized successfully")

        try:
            admin_user = user_service.create_default_super_admin()
            logger.info(f"Default super admin ready: {admin_user.email}")
        except Exception as e:
            logger.info(f"Default super admin already exists or error: {e}")

        ai_image_batch_service.start_background_processor()

        try:
            from services.redis_service import RedisService

            _redis_boot = RedisService()
            _redis_boot._ensure_meta_schema()
            _redis_boot._ensure_search_index()
        except Exception as e:
            logger.warning(f"Redis cache bootstrap skipped: {e}")

        logger.info("Application startup completed successfully")

    except Exception as e:
        logger.error(f"Error during application startup: {e}")
        raise

    yield

    await ai_image_batch_service.stop_background_processor()
    logger.info("Shutting down Product Manager Web Application")


app = FastAPI(
    title="Product Manager API",
    description="A modern web API for product management with authentication and authorization",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(RequestContextMiddleware)

DEV_ORIGINS = [
    "http://localhost",
    "http://localhost:8000",
    "http://localhost:8001",
    "http://localhost:8002",
    "http://localhost:8003",
    "http://127.0.0.1",
    "http://127.0.0.1:8000",
    "http://127.0.0.1:8001",
    "http://127.0.0.1:8002",
    "http://127.0.0.1:8003",
]

if app_settings.ENVIRONMENT == "development":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=DEV_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=(
            r"^https:\/\/("
            r"([a-z0-9-]+\.)*"
            r"(example\.com)"
            r")$"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.add_exception_handler(ProductManagerException, product_manager_exception_handler)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


@app.get("/api/")
async def root() -> dict[str, Any]:
    """Root endpoint.

    Returns:
        Dictionary with API information
    """
    return {
        "message": "Product Manager API",
        "version": "1.0.0",
        "docs": "/docs",
        "status": "running",
    }


@app.get("/health/")
async def health_check() -> dict[str, Any]:
    """Health check endpoint.

    Returns:
        Dictionary with health status information
    """
    try:
        db_status = "healthy" if db_manager.check_database_exists() else "unhealthy"

        return {
            "status": "healthy",
            "database": db_status,
            "timestamp": datetime.now(UTC).isoformat(),
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.now(UTC).isoformat(),
        }


app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(products.router, prefix="/api/products", tags=["Products"])
app.include_router(blogs.router, prefix="/api/blogs", tags=["Blogs"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(config.router, prefix="/api/config", tags=["Configuration"])
app.include_router(settings.router, prefix="/api/settings", tags=["Settings"])
app.include_router(brands.router, prefix="/api/brands", tags=["Brands"])
app.include_router(
    product_families.router, prefix="/api/product-families", tags=["Product Families"]
)
app.include_router(metafields.router, prefix="/api/metafields", tags=["Metafields"])
app.include_router(channels.router, prefix="/api/channels", tags=["Channels"])
app.include_router(packs.router, prefix="/api/packs", tags=["Packs"])
app.include_router(categories.router, prefix="/api/categories", tags=["Categories"])
app.include_router(images.router, prefix="/api/images", tags=["Images"])
app.include_router(
    external_access.router,
    prefix="/api/external-access",
    tags=["External Access"],
)


FRONTEND_DIST = ""
FRONTEND_DIR = ""

if os.path.exists("./frontend/dist"):
    FRONTEND_DIST = "./frontend/dist"
elif os.path.exists("../frontend/dist"):
    FRONTEND_DIST = "../frontend/dist"

if os.path.exists("./frontend"):
    FRONTEND_DIR = "./frontend"
elif os.path.exists("../frontend"):
    FRONTEND_DIR = "../frontend"

if FRONTEND_DIST:
    app.mount("/assets", StaticFiles(directory=f"{FRONTEND_DIST}/assets"), name="assets")

    if os.path.exists(f"{FRONTEND_DIST}/css"):
        app.mount("/css", StaticFiles(directory=f"{FRONTEND_DIST}/css"), name="css")
    if os.path.exists(f"{FRONTEND_DIST}/js"):
        app.mount("/js", StaticFiles(directory=f"{FRONTEND_DIST}/js"), name="js")

    if os.path.exists(f"{FRONTEND_DIST}/firebase-config.js"):

        @app.get("/firebase-config.js")
        async def serve_firebase_config() -> FileResponse:
            return FileResponse(f"{FRONTEND_DIST}/firebase-config.js")

    @app.get("/{full_path:path}")
    async def serve_react_app(full_path: str) -> Any | dict:
        """
        Serve React app for all routes.
        This allows React Router to handle client-side routing.
        API routes are already defined above, so they won't reach here.
        """
        index_path = os.path.join(FRONTEND_DIST, "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path)
        else:
            logger.error("React app index.html not found")
            return {
                "detail": "React app not found. Please run 'npm run build' in frontend directory."
            }

else:
    logger.error("React app not built. Please run 'npm run build' in frontend directory.")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True, log_level="info")
