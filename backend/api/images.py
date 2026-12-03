"""
Images API endpoints for Product Manager Web Application

This module provides API endpoints for Images management (Firestore storage).
"""

import base64
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import Any

import requests
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from auth.jwt import (
    get_current_active_user,
    get_current_super_admin_user,
    require_contributor_or_admin,
    require_editor_or_admin,
)
from config.settings import settings
from models.image import (
    AIImageBatchJobCreateRequest,
    AIImageBatchJobListResponse,
    AIImageBatchJobResponse,
    AIImageBatchSelectionRequest,
    AIImageSaveRequest,
    AIImageSourceBase64Request,
    AIImageSourceBase64Response,
    ImageCreate,
    ImageDelete,
    ImageRenameResponse,
    ImageRenameSyncStatusResponse,
    ImageResponse,
    ImagesListResponse,
    ImageUpdate,
    ImageUpdateByUrl,
    LogisticsImageAnalysisRequest,
    LogisticsImageAnalysisResponse,
    ShopifyMetafieldFileUploadRequest,
    ShopifyMetafieldFileUploadResponse,
)
from models.user import User
from services.ai_image_batch_service import ai_image_batch_service
from services.ai_service import ai_service
from services.firebase_manager import FirebaseManager
from services.firebase_service import FirebaseService
from services.image_service import image_service
from services.redis_config import RedisConfig
from services.redis_service import RedisService
from services.shopify_service import ShopifyService
from utils.file_validation import (
    validate_base64_image,
    validate_url,
)
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()

firebase_service = FirebaseService()
firebase_manager = FirebaseManager()
redis_service = RedisService()
shopify_service = ShopifyService(country="FR")
gallery_bucket = settings.FIREBASE_GALLERY_BUCKET


def _upload_image(image: ImageCreate) -> tuple:
    """Upload to Shopify and Firebase Storage; return (firebase URL, Shopify image ID)."""

    try:
        if not image.base_64:
            return None, None

        shopify_image_id = shopify_service.upload_image(
            image.filename, image.base_64, alt=image.alt_text
        )
        if not shopify_image_id:
            logger.error(f"Failed to upload image to Shopify: {image.filename} {image.id}")

        image_url = firebase_manager.upload_file_from_base64(
            base64_data=image.base_64,
            destination_path=image.filename,
            bucket_name=gallery_bucket,
        )
        logger.info(f"Uploaded image to firebase: {image.filename}")
        logger.info(f"Image URL: {image_url}")

        return image_url, shopify_image_id
    except Exception as e:
        logger.error(f"Error uploading image: {e}")
        return None, None


def _delete_image(image: ImageDelete) -> None:
    """Delete image from Firebase Storage."""

    try:
        if image.shopify_image_id:
            shopify_success = shopify_service.delete_image(image.shopify_image_id)
            if not shopify_success:
                logger.error(f"Failed to delete image {image.shopify_image_id} from Shopify")
        firebase_manager.delete_file_by_url(image.url)
        logger.info(f"Deleted image from firebase: {image.url}")
    except Exception as e:
        logger.error(f"Error deleting image: {e}")


def _get_image_base64(image_url: str, session: requests.Session) -> tuple[str | None, int]:
    """Get image base64 from image URL."""

    try:
        response = session.get(image_url)
        response.raise_for_status()
        file_size = len(response.content)
        return base64.b64encode(response.content).decode("utf-8"), file_size
    except Exception as e:
        logger.error(f"Error getting image base64 from image URL: {e}")
        return None, 0


def _copy_shopify_images_to_firebase_parallel(
    images: list[ImageResponse], max_workers: int = 8
) -> list[dict[str, Any]]:
    """Copy Shopify images to Firebase in parallel.

    Args:
        images: List of Shopify images to copy
        max_workers: Maximum number of workers to use

    Returns:
        List of images copied to Firebase
    """
    session = requests.Session()
    results: list[dict[str, Any]] = []
    errors = 0

    def worker(image: ImageResponse) -> dict[str, Any] | None:
        base64_data, file_size = _get_image_base64(image.url, session)
        if not base64_data:
            return None

        image_url = firebase_manager.upload_file_from_base64(
            base64_data=base64_data,
            destination_path=image.filename,
            bucket_name=gallery_bucket,
        )
        image_data = {
            "id": str(uuid.uuid4()),
            "filename": image.filename,
            "size": file_size,
            "alt_text": image.alt_text,
            "url": image_url,
            "shopify_image_id": image.shopify_image_id,
            "created_at": image.created_at,
        }
        firebase_service.add_image(image_data)
        return image_data

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(worker, image) for image in images]
        for future in as_completed(futures):
            try:
                image_data = future.result()
                if image_data is None:
                    errors += 1
                else:
                    results.append(image_data)
            except Exception as e:
                errors += 1
                logger.error(f"Worker failed: {e}")

    redis_service.set_images(results)
    logger.info(f"Copied {len(results)} images to firebase. Failed: {errors}")
    return results


@router.get("", response_model=ImagesListResponse)
async def get_images(
    current_user: User = Depends(get_current_active_user),
) -> ImagesListResponse:
    """
    Get all images (Contributor, Viewer, Editor, Super Admin)
    """

    images, total = await run_in_threadpool(redis_service.get_images)
    logger.info(f"Returning {total} images to user {current_user.username} {current_user.email}")

    return ImagesListResponse(images=images, total=total)


@router.get("/actions/by-url", response_model=ImageResponse)
async def get_image_by_url(
    image_url: str = Query(..., description="Image URL"),
    current_user: User = Depends(get_current_active_user),
) -> ImageResponse:
    """Get a gallery image by URL or URL-derived filename."""

    logger.info(f"Fetching image by URL for user {current_user.username} {current_user.email}")
    image = image_service.get_image_by_url(image_url)
    if not image:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    return ImageResponse(**image)


@router.post(
    "/ai-source-base64",
    response_model=AIImageSourceBase64Response,
    status_code=status.HTTP_200_OK,
)
async def get_ai_source_base64(
    request: AIImageSourceBase64Request,
    current_user: User = Depends(require_contributor_or_admin),
) -> AIImageSourceBase64Response:
    """Fetch an existing image URL server-side and return it as base64 data URL."""

    try:
        validate_url(request.image_url, "Image URL")
        with requests.Session() as session:
            base64_data, _ = _get_image_base64(request.image_url, session)

        if not base64_data:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to fetch source image",
            )

        content_type = "image/jpeg"
        lowered_url = request.image_url.lower()
        if ".png" in lowered_url:
            content_type = "image/png"
        elif ".webp" in lowered_url:
            content_type = "image/webp"
        elif ".gif" in lowered_url:
            content_type = "image/gif"

        logger.info(
            f"Converted AI source image to base64 for user "
            f"{current_user.username} {current_user.email}"
        )
        return AIImageSourceBase64Response(image_base64=f"data:{content_type};base64,{base64_data}")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error converting AI source image to base64: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to prepare AI source image",
        )


@router.post(
    "/ai-analyze-logistics",
    response_model=LogisticsImageAnalysisResponse,
    status_code=status.HTTP_200_OK,
)
async def analyze_logistics_images(
    request: LogisticsImageAnalysisRequest,
    current_user: User = Depends(get_current_active_user),
) -> LogisticsImageAnalysisResponse:
    """Analyze logistics/packaging images and extract structured product data using GPT-4o."""
    try:
        formatted_text = await run_in_threadpool(
            ai_service.analyze_logistics_images, request.image_urls
        )
        logger.info(
            "Analyzed %d logistics images for user %s",
            len(request.image_urls),
            current_user.username,
        )
        if request.product_sku:
            await run_in_threadpool(
                firebase_service.update_product,
                request.product_sku,
                {"ai_text_extract": formatted_text},
                "merge",
            )
            client = redis_service.client
            if client is not None:
                redis_key = RedisConfig.AI_TEXT_EXTRACT_KEY.format(sku=request.product_sku)
                client.set(redis_key, formatted_text, ex=RedisConfig.EXPIRATION_LARGE)
            logger.info("Persisted ai_text_extract for product %s", request.product_sku)
        return LogisticsImageAnalysisResponse(formatted_text=formatted_text)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error analyzing logistics images: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to analyze logistics images",
        )


@router.get(
    "/ai-analyze-logistics/{sku}",
    response_model=LogisticsImageAnalysisResponse,
    status_code=status.HTTP_200_OK,
)
async def get_logistics_analysis(
    sku: str,
    current_user: User = Depends(get_current_active_user),
) -> LogisticsImageAnalysisResponse:
    """Return the stored ai_text_extract for a product (Redis first, Firestore fallback)."""
    try:
        client = redis_service.client
        if client is not None:
            redis_key = RedisConfig.AI_TEXT_EXTRACT_KEY.format(sku=sku)
            cached = client.get(redis_key)
            if cached:
                return LogisticsImageAnalysisResponse(formatted_text=str(cached))

        product = await run_in_threadpool(firebase_service.get_product, sku)
        text = product.get("ai_text_extract", "") if product else ""
        if text and client is not None:
            redis_key = RedisConfig.AI_TEXT_EXTRACT_KEY.format(sku=sku)
            client.set(redis_key, text, ex=RedisConfig.EXPIRATION_LARGE)
        return LogisticsImageAnalysisResponse(formatted_text=str(text))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error loading logistics analysis for {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load logistics analysis",
        )


@router.post("/ai-save", response_model=ImageResponse, status_code=status.HTTP_201_CREATED)
async def save_ai_image(
    request: AIImageSaveRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> ImageResponse:
    """Save an AI-generated result to the media library without calling Shopify."""

    try:
        _, decoded_bytes = validate_base64_image(request.image_base64)
        resized_bytes, _, _ = ai_image_batch_service._resize_generated_image(decoded_bytes)
        webp_bytes = ai_image_batch_service._convert_to_webp(resized_bytes)
        image_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        safe_provider = request.provider.lower()
        filename = (
            request.filename or f"ai-generated/{safe_provider}_{int(now.timestamp() * 1000)}.webp"
        )
        if not filename.endswith(".webp"):
            filename = f"{filename.rsplit('.', 1)[0]}.webp"

        uploaded_image_url = firebase_manager.upload_file_from_base64(
            f"data:image/webp;base64,{base64.b64encode(webp_bytes).decode('utf-8')}",
            filename,
            "image/webp",
            bucket_name=gallery_bucket,
        )
        if not uploaded_image_url:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save generated image to media library",
            )

        image_data = {
            "id": image_id,
            "filename": filename.split("/")[-1],
            "size": len(webp_bytes),
            "alt_text": request.alt_text,
            "url": uploaded_image_url,
            "shopify_image_id": None,
            "created_at": now,
        }
        firebase_service.add_image(image_data)
        redis_service.set_image(image_id, image_data)

        logger.info(
            f"Saved AI image for provider {request.provider} by user "
            f"{current_user.username} {current_user.email}"
        )
        return ImageResponse(**image_data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving AI image: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save AI image",
        )


@router.post(
    "/ai-jobs", response_model=AIImageBatchJobResponse, status_code=status.HTTP_201_CREATED
)
async def create_ai_image_job(
    request: AIImageBatchJobCreateRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> AIImageBatchJobResponse:
    """Create an asynchronous AI image generation job."""

    try:
        validate_base64_image(request.image_base64)
        job = await run_in_threadpool(ai_image_batch_service.create_job, request, current_user)
        return AIImageBatchJobResponse(**job)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Error creating AI image job: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create AI image job",
        ) from exc


@router.get("/ai-jobs", response_model=AIImageBatchJobListResponse)
async def list_ai_image_jobs(
    product_sku: str | None = Query(None, description="Optional related product SKU"),
    current_user: User = Depends(require_contributor_or_admin),
) -> AIImageBatchJobListResponse:
    """List AI image jobs for the current user."""

    jobs = await run_in_threadpool(ai_image_batch_service.list_jobs, current_user.id, product_sku)
    return AIImageBatchJobListResponse(
        jobs=[AIImageBatchJobResponse(**job) for job in jobs],
        total=len(jobs),
    )


@router.get("/ai-jobs/{job_id}", response_model=AIImageBatchJobResponse)
async def get_ai_image_job(
    job_id: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> AIImageBatchJobResponse:
    """Get one AI image job for the current user."""

    try:
        job = await run_in_threadpool(ai_image_batch_service.get_job, job_id, current_user.id)
        return AIImageBatchJobResponse(**job)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/ai-jobs/process-due", status_code=status.HTTP_200_OK)
async def process_due_ai_image_jobs(
    background_tasks: BackgroundTasks,
    force_all: bool = Query(True, description="When true, process all pending jobs immediately"),
    current_user: User = Depends(require_contributor_or_admin),
) -> dict[str, int | bool]:
    """Manually process due AI image jobs."""

    _ = current_user
    queued_jobs = await run_in_threadpool(ai_image_batch_service.count_due_jobs, force_all)
    submitted = ai_image_batch_service.submit_due_jobs_processing(force_all)
    if not submitted:
        background_tasks.add_task(ai_image_batch_service.submit_due_jobs_processing, force_all)
    return {
        "queued_jobs": queued_jobs,
        "submitted": submitted,
    }


@router.post(
    "/ai-jobs/{job_id}/select", response_model=ImageResponse, status_code=status.HTTP_201_CREATED
)
async def select_ai_image_job_result(
    job_id: str,
    request: AIImageBatchSelectionRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> ImageResponse:
    """Select a completed render and save it as a WebP image."""

    try:
        image_data = await run_in_threadpool(
            ai_image_batch_service.select_result,
            job_id,
            request.result_id,
            current_user.id,
            request.filename,
            request.alt_text,
        )
        return ImageResponse(**image_data)
    except ValueError as exc:
        detail = str(exc)
        status_code = (
            status.HTTP_404_NOT_FOUND
            if "not found" in detail.lower()
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except Exception as exc:
        logger.error("Error selecting AI image job result: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save selected AI image",
        ) from exc


@router.post(
    "/ai-jobs/{job_id}/cancel",
    response_model=AIImageBatchJobResponse,
    status_code=status.HTTP_200_OK,
)
async def cancel_ai_image_job(
    job_id: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> AIImageBatchJobResponse:
    """Cancel an in-progress AI image job."""

    try:
        job = await run_in_threadpool(ai_image_batch_service.cancel_job, job_id, current_user.id)
        return AIImageBatchJobResponse(**job)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Error cancelling AI image job: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel AI image job",
        ) from exc


@router.post(
    "/ai-jobs/{job_id}/results/{result_id}/reject",
    response_model=AIImageBatchJobResponse,
    status_code=status.HTTP_200_OK,
)
async def reject_ai_image_job_result(
    job_id: str,
    result_id: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> AIImageBatchJobResponse:
    """Reject one generated render and remove its stored image."""

    try:
        job = await run_in_threadpool(
            ai_image_batch_service.reject_result,
            job_id,
            result_id,
            current_user.id,
        )
        return AIImageBatchJobResponse(**job)
    except ValueError as exc:
        detail = str(exc)
        status_code = (
            status.HTTP_404_NOT_FOUND
            if "not found" in detail.lower()
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except Exception as exc:
        logger.error("Error rejecting AI image job result: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reject AI image result",
        ) from exc


@router.delete("/ai-jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ai_image_job(
    job_id: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> None:
    """Delete a finished or cancelled AI image job from history."""

    try:
        await run_in_threadpool(ai_image_batch_service.delete_job, job_id, current_user.id)
    except ValueError as exc:
        detail = str(exc)
        status_code = (
            status.HTTP_404_NOT_FOUND
            if "not found" in detail.lower()
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except Exception as exc:
        logger.error("Error deleting AI image job: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete AI image job",
        ) from exc


async def _fetch_ai_result_bytes(result_id: str) -> tuple[bytes, str]:
    """Fetch AI result image bytes via Firebase Admin SDK (bypasses public URL restrictions).

    Args:
        result_id: The AI image result ID.

    Returns:
        Tuple of (image_bytes, model_name).

    Raises:
        HTTPException: 404 if not found, 502 if storage fetch fails.
    """
    rows = await run_in_threadpool(
        ai_image_batch_service._fetch_rows,
        "SELECT storage_url, model_name FROM ai_image_results WHERE id = ?",
        (result_id,),
    )
    if not rows or not rows[0].get("storage_url"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Result not found")

    row = rows[0]
    try:
        image_bytes: bytes = await run_in_threadpool(
            firebase_manager.download_file_bytes_by_url, row["storage_url"]
        )
    except Exception as exc:
        logger.error("Failed to fetch AI render from storage: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to fetch image from storage",
        ) from exc

    return image_bytes, row["model_name"]


@router.get("/ai-jobs/results/{result_id}/download")
async def download_ai_image_result(
    result_id: str,
    current_user: User = Depends(get_current_active_user),
) -> Response:
    """Proxy-download a generated AI image so the browser saves it as a file."""
    image_bytes, model_name = await _fetch_ai_result_bytes(result_id)
    safe_name = model_name.replace(" ", "-").lower()
    return Response(
        content=image_bytes,
        media_type="image/webp",
        headers={"Content-Disposition": f'attachment; filename="ai-render-{safe_name}.webp"'},
    )


@router.get("/ai-jobs/results/{result_id}/preview")
async def preview_ai_image_result(result_id: str) -> Response:
    """Serve a generated AI image for inline preview via the Admin SDK.

    No authentication required — result IDs are UUIDs and images are intended
    to be readable by anyone with the link (mirroring the original public_url intent).
    """
    image_bytes, _ = await _fetch_ai_result_bytes(result_id)
    return Response(
        content=image_bytes,
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.post(
    "/shopify-metafield-file",
    response_model=ShopifyMetafieldFileUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_shopify_metafield_file(
    request: ShopifyMetafieldFileUploadRequest,
    current_user: User = Depends(require_editor_or_admin),
) -> ShopifyMetafieldFileUploadResponse:
    """
    Upload an image to the configured Shopify store and return a MediaImage GID
    for product metafield definitions of type file_reference (or list items).
    """
    try:
        validate_base64_image(request.image)
    except HTTPException:
        raise

    try:
        raw_id = await run_in_threadpool(
            shopify_service.upload_image,
            request.filename,
            request.image,
            request.filename,
            request.lang,
        )
    except Exception as e:
        logger.error(
            "Shopify metafield file upload failed for %s: %s",
            current_user.username,
            e,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e) or "Failed to upload file to Shopify",
        ) from e

    if not raw_id:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Shopify did not return a file id",
        )

    gid = raw_id if str(raw_id).startswith("gid://") else f"gid://shopify/MediaImage/{raw_id}"
    logger.info(
        "Uploaded Shopify metafield file for user %s -> %s",
        current_user.username,
        gid,
    )
    return ShopifyMetafieldFileUploadResponse(gid=gid)


@router.get("/update-firebase-images")
async def update_firebase_images(
    current_user: User = Depends(get_current_super_admin_user),
) -> dict[str, str]:
    """
    Update Firebase images from Shopify (Super Admin only)
    """
    shopify_images = shopify_service.get_images()
    logger.info(f"Found {len(shopify_images)} Shopify images")
    original_images, _ = await run_in_threadpool(redis_service.get_images)
    logger.info(f"Found {len(original_images)} original images")
    original_images_shopify_ids = {
        image.get("shopify_image_id") for image in original_images if image.get("shopify_image_id")
    }
    new_shopify_images = [
        image
        for image in shopify_images
        if image.shopify_image_id not in original_images_shopify_ids
    ]
    logger.info(f"Found {len(new_shopify_images)} new Shopify images")
    _copy_shopify_images_to_firebase_parallel(new_shopify_images)
    logger.info(
        f"Updated Firebase images from Shopify by user {current_user.username} {current_user.email}"
    )
    return {"message": "Firebase images updated successfully"}


@router.post("", response_model=ImageResponse, status_code=status.HTTP_201_CREATED)
async def create_image(
    image: ImageCreate,
    current_user: User = Depends(require_editor_or_admin),
) -> ImageResponse:
    """
    Create a new image (Editor, Super Admin)
    Accepts base64-encoded images from frontend and uploads them to Firebase Storage
    """
    try:
        image_id = str(uuid.uuid4())
        now = datetime.now(UTC)

        uploaded_image_url, shopify_image_id = _upload_image(image)

        image_data = {
            "id": image_id,
            "filename": image.filename,
            "size": image.size,
            "alt_text": image.alt_text,
            "url": uploaded_image_url,
            "shopify_image_id": shopify_image_id,
            "created_at": now,
        }

        firebase_service.add_image(image_data)
        redis_service.set_image(image_id, image_data)
        logger.info(f"Image created successfully: {image.filename}")
        logger.info(f"Image created by user {current_user.username} {current_user.email}")
        return ImageResponse(
            id=image_id,
            filename=image.filename,
            size=image.size,
            alt_text=image.alt_text,
            url=uploaded_image_url,
            shopify_image_id=shopify_image_id,
            created_at=now,
        )

    except Exception as e:
        logger.error(f"Error creating image: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create image",
        )


@router.put("/{image_id}", response_model=ImageResponse)
async def update_image(
    image_id: str,
    image: ImageUpdate,
    current_user: User = Depends(require_contributor_or_admin),
) -> ImageResponse:
    """
    Update an existing image - alt text or filename (Contributor, Super Admin)
    """

    existing_image = firebase_service.get_image(image_id)
    if not existing_image:
        logger.error(f"Image with ID {image_id} not found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found")

    logger.info(f"Updating image {image_id} by user {current_user.username} {current_user.email}")
    if image.alt_text != existing_image.get("alt_text"):
        existing_image["alt_text"] = image.alt_text

    firebase_service.update_image(image_id, existing_image)
    existing_alt_text = existing_image.get("alt_text")
    existing_image_id = existing_image.get("shopify_image_id")
    if isinstance(existing_image_id, str) and existing_image_id:
        shopify_update = shopify_service.update_image(
            existing_image_id,
            alt=existing_alt_text,
        )
        if not shopify_update.get("success"):
            logger.error(f"Failed to update image {image_id} in Shopify")
    logger.info(f"Image {image_id} updated by user {current_user.username} {current_user.email}")
    redis_service.set_image(image_id, existing_image)
    return ImageResponse(**existing_image)


@router.get(
    "/actions/rename-by-url/{task_id}",
    response_model=ImageRenameSyncStatusResponse,
)
async def get_image_rename_sync_status(
    task_id: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> ImageRenameSyncStatusResponse:
    """Get background sync status for an image rename request."""

    _ = current_user
    task_status = image_service.get_rename_sync_status(task_id)
    if not task_status:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sync task not found")

    return ImageRenameSyncStatusResponse(
        task_id=task_id,
        status=task_status.get("status", "pending"),
        errors=task_status.get("errors", []),
    )


@router.put("/actions/rename-by-url", response_model=ImageRenameResponse)
async def update_image_by_url(
    image: ImageUpdateByUrl,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_contributor_or_admin),
) -> ImageRenameResponse:
    """Update an existing image by URL - filename and alt text."""

    logger.info(
        f"Updating image by URL {image.image_url} by user "
        f"{current_user.username} {current_user.email}"
    )
    try:
        response_payload, sync_replacements = image_service.rename_image_by_url(image)
    except ValueError as exc:
        detail = str(exc)
        status_code = (
            status.HTTP_404_NOT_FOUND
            if detail == "Image not found"
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except RuntimeError as exc:
        detail = str(exc)
        status_code = (
            status.HTTP_502_BAD_GATEWAY
            if detail == "Failed to update image in Shopify"
            else status.HTTP_500_INTERNAL_SERVER_ERROR
        )
        raise HTTPException(status_code=status_code, detail=detail) from exc

    sync_task_id = None
    if sync_replacements:
        sync_task_id = image_service.create_rename_sync_task()
        background_tasks.add_task(
            image_service.sync_related_product_image_urls,
            sync_task_id,
            sync_replacements,
            image.product_sku,
        )

    response_payload["sync_task_id"] = sync_task_id

    return ImageRenameResponse(**response_payload)


@router.delete("/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_image(
    image_id: str, current_user: User = Depends(get_current_super_admin_user)
) -> None:
    """
    Delete an image (Super Admin only)
    """

    image_data = firebase_service.get_image(image_id)
    logger.info(f"Deleting image {image_id} by user {current_user.username} {current_user.email}")
    if not image_data:
        logger.error(f"Image with ID {image_id} not found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    _delete_image(
        ImageDelete(
            id=image_id,
            url=image_data.get("url"),
            shopify_image_id=image_data.get("shopify_image_id"),
        )
    )
    firebase_service.delete_image(image_id)
    redis_service.delete_image_from_cache(image_id)
    logger.info(f"Image deleted successfully: {image_id} {image_data.get('filename')}")
    logger.info(f"Deleted by user {current_user.username} {current_user.email}")
