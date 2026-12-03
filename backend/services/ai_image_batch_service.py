"""
Asynchronous AI image batch service.

This service backs the restored batch-image UI flow. The original stash did not
include this file, so this implementation provides the missing orchestration:
job persistence, result generation with the existing provider services, and
selection/rejection lifecycle management.
"""

import base64
import io
import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from typing import Any

import requests
from PIL import Image

from config.settings import settings
from models.image import AIImageBatchJobCreateRequest
from models.user import User
from services.database import db_manager
from services.firebase_manager import FirebaseManager
from services.firebase_service import FirebaseService
from services.redis_service import RedisService
from utils.ai_prompts import build_image_enhancement_prompt
from utils.file_validation import validate_base64_image
from utils.logging_config import get_logger

logger = get_logger(__name__)


class AIImageBatchService:
    """Persist and process AI image generation jobs."""

    _JOBS_LIST_CACHE_TTL_SECONDS = 30
    _JOB_RESPONSE_COLUMNS = """
        id,
        user_id,
        username,
        product_sku,
        image_source,
        status,
        selected_result_id,
        openai_batch_id,
        openai_batch_status,
        gemini_batch_id,
        gemini_batch_status,
        scheduled_for,
        submitted_at,
        completed_at,
        last_error,
        created_at,
        updated_at
    """

    def __init__(self) -> None:
        self.firebase_manager = FirebaseManager()
        self.firebase_service = FirebaseService()
        self.redis_service = RedisService()
        self._stop_event = threading.Event()
        self._worker_thread: threading.Thread | None = None
        self._manual_run_thread: threading.Thread | None = None
        self._manual_run_lock = threading.Lock()
        self._job_key_overrides: dict[str, dict[str, str | None]] = {}
        # In-cycle flag: prevents multiple Gemini calls within one process_due_jobs run.
        self._gemini_circuit_tripped = False
        # Persistent back-off: when PERMISSION_DENIED, skip Gemini until the next scheduled batch.
        self._gemini_denied_until: datetime | None = None

    def _slugify_model_key(self, provider: str, model_name: str) -> str:
        raw = f"{provider}-{model_name}".lower()
        return "".join(ch if ch.isalnum() else "-" for ch in raw).strip("-")

    def _parse_model_list(self, raw_value: str | None, fallback: list[str]) -> list[str]:
        """Parse a comma-separated env var into a clean model list."""
        values = [item.strip() for item in (raw_value or "").split(",") if item.strip()]
        return values or fallback

    def _build_prompt(self, prompt: str) -> str:
        """Build the full image-enhancement prompt used by batch providers."""
        return build_image_enhancement_prompt(prompt)

    def _validate_api_key(self, api_key: str | None, env_name: str) -> str:
        """Validate a provider API key loaded from settings or a one-time override."""
        if not api_key:
            raise ValueError(f"{env_name} is not set")
        if len(api_key) < 10:
            raise ValueError(f"{env_name} appears invalid - too short")
        return api_key

    def _get_provider_api_key(self, provider: str, override: str | None = None) -> str:
        """Resolve and validate the API key for the requested image provider."""
        resolved_override = (override or "").strip()
        if provider == "openai":
            api_key = resolved_override or settings.OPENAI_IMAGE_API_KEY
            return self._validate_api_key(api_key, "OPENAI_IMAGE_API_KEY")
        if provider == "gemini":
            api_key = resolved_override or settings.GEMINI_IMAGE_API_KEY
            return self._validate_api_key(api_key, "GEMINI_IMAGE_API_KEY")
        raise ValueError(f"Unsupported provider: {provider}")

    def _resize_generated_image(
        self, image_bytes: bytes, max_size: int = 1600
    ) -> tuple[bytes, int, int]:
        """Resize generated images to a practical library size."""
        with Image.open(io.BytesIO(image_bytes)) as image:
            converted = image.convert("RGBA")
            width, height = converted.size
            longest = max(width, height)
            if longest > max_size:
                scale = max_size / float(longest)
                converted = converted.resize(
                    (int(width * scale), int(height * scale)),
                    Image.Resampling.LANCZOS,
                )
            output = io.BytesIO()
            converted.save(output, format="PNG")
            return output.getvalue(), converted.width, converted.height

    def _normalize_source_image_to_webp(
        self, image_bytes: bytes, max_size: int = 1024
    ) -> tuple[str, int, int]:
        """Normalize the user-selected source image into a lightweight WebP data URL."""
        with Image.open(io.BytesIO(image_bytes)) as image:
            converted = image.convert("RGBA")
            width, height = converted.size
            longest = max(width, height)
            if longest > max_size:
                scale = max_size / float(longest)
                converted = converted.resize(
                    (int(width * scale), int(height * scale)),
                    Image.Resampling.LANCZOS,
                )
            output = io.BytesIO()
            converted.save(output, format="WEBP", quality=86, method=6)
            encoded = base64.b64encode(output.getvalue()).decode("utf-8")
            return f"data:image/webp;base64,{encoded}", converted.width, converted.height

    def _convert_to_webp(self, image_bytes: bytes) -> bytes:
        """Convert generated image bytes to WebP for storage."""
        with Image.open(io.BytesIO(image_bytes)) as image:
            converted = image.convert("RGBA")
            output = io.BytesIO()
            converted.save(output, format="WEBP", quality=92, method=6)
            return output.getvalue()

    def _provider_configs(
        self, overrides: dict[str, str | None] | None = None
    ) -> list[dict[str, str]]:
        """Return enabled provider/model pairs for job creation."""
        providers: list[dict[str, str]] = []
        overrides = overrides or {}

        if settings.AI_IMAGE_BATCH_ENABLE_OPENAI and (
            overrides.get("openai") or settings.OPENAI_IMAGE_API_KEY
        ):
            openai_models = self._parse_model_list(
                settings.OPENAI_IMAGE_BATCH_MODELS,
                [],
            )
            for model_name in openai_models:
                providers.append(
                    {
                        "provider": "openai",
                        "preview_provider": "chatgpt",
                        "model_name": model_name,
                        "model_key": self._slugify_model_key("openai", model_name),
                    }
                )

        if settings.AI_IMAGE_BATCH_ENABLE_GEMINI and (
            overrides.get("gemini") or settings.GEMINI_IMAGE_API_KEY
        ):
            gemini_models = self._parse_model_list(
                settings.GEMINI_IMAGE_BATCH_MODELS,
                [],
            )
            for model_name in gemini_models:
                providers.append(
                    {
                        "provider": "gemini",
                        "preview_provider": "gemini",
                        "model_name": model_name,
                        "model_key": self._slugify_model_key("gemini", model_name),
                    }
                )

        return providers

    def _next_batch_schedule(self, now: datetime | None = None) -> datetime:
        """Return the next configured batch submission time."""
        current = now or datetime.now(UTC)
        scheduled = current.replace(
            hour=settings.AI_IMAGE_BATCH_SUBMIT_HOUR,
            minute=0,
            second=0,
            microsecond=0,
        )
        if scheduled <= current:
            scheduled += timedelta(days=1)
        return scheduled

    def _fetch_rows(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
        return [dict(row) for row in rows]

    def _execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            conn.commit()

    def _execute_many(self, statements: list[tuple[str, tuple[Any, ...]]]) -> None:
        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            for query, params in statements:
                cursor.execute(query, params)
            conn.commit()

    def _raise_for_status_with_details(self, response: requests.Response, context: str) -> None:
        """Raise HTTP errors with provider response details attached."""
        try:
            response.raise_for_status()
            return
        except requests.HTTPError as exc:
            body_preview = response.text[:1200]
            logger.error(
                "%s failed with status %s. Response body: %s",
                context,
                response.status_code,
                body_preview,
            )
            raise ValueError(
                f"{context} failed with status {response.status_code}: {body_preview}"
            ) from exc

    def _decode_batch_map(self, raw_value: str | None) -> dict[str, str]:
        """Decode stored batch metadata map from the job row."""
        if not raw_value:
            return {}
        try:
            parsed = json.loads(raw_value)
            if isinstance(parsed, dict):
                return {str(key): str(value) for key, value in parsed.items() if value is not None}
        except json.JSONDecodeError:
            logger.warning("Failed to decode batch metadata map: %s", raw_value)
        return {}

    def _encode_batch_map(self, value: dict[str, str]) -> str | None:
        """Encode batch metadata map for storage."""
        return json.dumps(value, separators=(",", ":")) if value else None

    def _update_job_batch_tracking(
        self,
        job: dict[str, Any],
        provider: str,
        *,
        batch_ids: dict[str, str] | None = None,
        statuses: dict[str, str] | None = None,
        input_file_ids: dict[str, str] | None = None,
        output_file_ids: dict[str, str] | None = None,
    ) -> None:
        """Persist provider batch metadata back onto the job row."""
        now = datetime.now(UTC)
        if provider == "openai":
            current_batch_ids = self._decode_batch_map(job.get("openai_batch_id"))
            current_statuses = self._decode_batch_map(job.get("openai_batch_status"))
            current_input_file_ids = self._decode_batch_map(job.get("openai_batch_input_file_id"))
            current_output_file_ids = self._decode_batch_map(job.get("openai_batch_output_file_id"))

            if batch_ids:
                current_batch_ids.update(batch_ids)
            if statuses:
                current_statuses.update(statuses)
            if input_file_ids:
                current_input_file_ids.update(input_file_ids)
            if output_file_ids:
                current_output_file_ids.update(output_file_ids)

            self._execute(
                """
                UPDATE ai_image_jobs
                SET openai_batch_id = ?,
                    openai_batch_status = ?,
                    openai_batch_input_file_id = ?,
                    openai_batch_output_file_id = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    self._encode_batch_map(current_batch_ids),
                    self._encode_batch_map(current_statuses),
                    self._encode_batch_map(current_input_file_ids),
                    self._encode_batch_map(current_output_file_ids),
                    now,
                    job["id"],
                ),
            )
            job["openai_batch_id"] = self._encode_batch_map(current_batch_ids)
            job["openai_batch_status"] = self._encode_batch_map(current_statuses)
            job["openai_batch_input_file_id"] = self._encode_batch_map(current_input_file_ids)
            job["openai_batch_output_file_id"] = self._encode_batch_map(current_output_file_ids)
            return

        if provider == "gemini":
            current_batch_ids = self._decode_batch_map(job.get("gemini_batch_id"))
            current_statuses = self._decode_batch_map(job.get("gemini_batch_status"))
            if batch_ids:
                current_batch_ids.update(batch_ids)
            if statuses:
                current_statuses.update(statuses)
            self._execute(
                """
                UPDATE ai_image_jobs
                SET gemini_batch_id = ?,
                    gemini_batch_status = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    self._encode_batch_map(current_batch_ids),
                    self._encode_batch_map(current_statuses),
                    now,
                    job["id"],
                ),
            )
            job["gemini_batch_id"] = self._encode_batch_map(current_batch_ids)
            job["gemini_batch_status"] = self._encode_batch_map(current_statuses)
            return

        raise ValueError(f"Unsupported provider batch tracking: {provider}")

    def _job_provider_api_key(self, job_id: str, provider: str) -> str:
        """Resolve the effective provider key for a persisted job."""
        overrides = self._job_key_overrides.get(job_id, {})
        return self._get_provider_api_key(provider, overrides.get(provider))

    def _jobs_cache_key(self, user_id: str, product_sku: str | None = None) -> str:
        if product_sku:
            return f"ai_image_jobs:product:{product_sku}"
        return f"ai_image_jobs:{user_id}:__all__"

    def _invalidate_jobs_cache(self, user_id: str, product_sku: str | None = None) -> None:
        """Invalidate both the full list and product-specific AI jobs cache."""
        self.redis_service.delete_cached(self._jobs_cache_key(user_id, None))
        if product_sku:
            self.redis_service.delete_cached(self._jobs_cache_key(user_id, product_sku))

    def _get_job_record(self, job_id: str) -> dict[str, Any] | None:
        rows = self._fetch_rows("SELECT * FROM ai_image_jobs WHERE id = ?", (job_id,))
        return rows[0] if rows else None

    def _get_job_response_record(self, job_id: str) -> dict[str, Any] | None:
        rows = self._fetch_rows(
            f"SELECT {self._JOB_RESPONSE_COLUMNS} FROM ai_image_jobs WHERE id = ?",
            (job_id,),
        )
        return rows[0] if rows else None

    def _build_jobs_payloads(self, job_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Build full job payloads using bulk queries instead of per-job lookups."""
        if not job_rows:
            return []

        job_ids = [row["id"] for row in job_rows]
        placeholders = ", ".join(["?"] * len(job_ids))

        prompts = self._fetch_rows(
            f"""
            SELECT *
            FROM ai_image_prompts
            WHERE job_id IN ({placeholders})
            ORDER BY sort_order ASC, created_at ASC
            """,
            tuple(job_ids),
        )
        results = self._fetch_rows(
            f"""
            SELECT *
            FROM ai_image_results
            WHERE job_id IN ({placeholders})
            ORDER BY created_at ASC
            """,
            tuple(job_ids),
        )

        prompts_by_job: dict[str, list[dict[str, Any]]] = {}
        for prompt in prompts:
            prompts_by_job.setdefault(prompt["job_id"], []).append(dict(prompt))

        results_by_prompt: dict[str, list[dict[str, Any]]] = {}
        for result in results:
            results_by_prompt.setdefault(result["prompt_id"], []).append(dict(result))

        payloads: list[dict[str, Any]] = []
        for job in job_rows:
            prompt_payloads = []
            for prompt in prompts_by_job.get(job["id"], []):
                prompt_payload = dict(prompt)
                prompt_payload["results"] = results_by_prompt.get(prompt["id"], [])
                prompt_payloads.append(prompt_payload)

            payload = dict(job)
            payload["prompts"] = prompt_payloads
            payloads.append(payload)

        return payloads

    def _build_job_payload(self, job_id: str) -> dict[str, Any]:
        job = self._get_job_response_record(job_id)
        if not job:
            raise ValueError("AI image job not found")

        return self._build_jobs_payloads([job])[0]

    def create_job(
        self, request: AIImageBatchJobCreateRequest, current_user: User
    ) -> dict[str, Any]:
        """Create a new persisted image generation job."""
        _, decoded_bytes = validate_base64_image(request.image_base64)
        compressed_source_data_url, _, _ = self._normalize_source_image_to_webp(decoded_bytes)
        prompt_values = [prompt.strip() for prompt in request.prompts if prompt.strip()]
        if not prompt_values:
            raise ValueError("At least one prompt is required")

        provider_configs = self._provider_configs(
            {
                "openai": request.temporary_openai_api_key,
                "gemini": request.temporary_gemini_api_key,
            }
        )
        if not provider_configs:
            raise ValueError("No AI image providers are configured")

        job_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        scheduled_for = self._next_batch_schedule(now)

        username = (
            getattr(current_user, "username", None)
            or getattr(current_user, "email", None)
            or "unknown"
        )

        statements: list[tuple[str, tuple[Any, ...]]] = [
            (
                """
                INSERT INTO ai_image_jobs (
                    id, user_id, username, product_sku, image_source,
                    source_image_base64, source_image_filename, status, scheduled_for,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    current_user.id,
                    username,
                    request.product_sku,
                    request.image_source,
                    compressed_source_data_url,
                    request.source_image_filename,
                    "pending",
                    scheduled_for,
                    now,
                    now,
                ),
            )
        ]

        for index, prompt_text in enumerate(prompt_values):
            prompt_id = str(uuid.uuid4())
            statements.append(
                (
                    """
                    INSERT INTO ai_image_prompts (
                        id, job_id, prompt_text, sort_order, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (prompt_id, job_id, prompt_text, index, "pending", now, now),
                )
            )
            for provider in provider_configs:
                result_id = str(uuid.uuid4())
                statements.append(
                    (
                        """
                        INSERT INTO ai_image_results (
                            id, job_id, prompt_id, provider, model_key, model_name,
                            status, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            result_id,
                            job_id,
                            prompt_id,
                            provider["provider"],
                            provider["model_key"],
                            provider["model_name"],
                            "pending",
                            now,
                            now,
                        ),
                    )
                )

        self._execute_many(statements)
        self._job_key_overrides[job_id] = {
            "openai": request.temporary_openai_api_key,
            "gemini": request.temporary_gemini_api_key,
        }
        self._invalidate_jobs_cache(current_user.id, request.product_sku)
        return self._build_job_payload(job_id)

    def list_jobs(self, user_id: str, product_sku: str | None = None) -> list[dict[str, Any]]:
        """List persisted jobs for a user."""
        cache_key = self._jobs_cache_key(user_id, product_sku)
        cached_jobs = self.redis_service.get_cached(cache_key)
        if isinstance(cached_jobs, list):
            return cached_jobs

        if product_sku:
            query = (
                f"SELECT {self._JOB_RESPONSE_COLUMNS} FROM ai_image_jobs"
                " WHERE product_sku = ? ORDER BY created_at DESC"
            )
            params: list[Any] = [product_sku]
        else:
            query = (
                f"SELECT {self._JOB_RESPONSE_COLUMNS} FROM ai_image_jobs"
                " WHERE user_id = ? ORDER BY created_at DESC"
            )
            params = [user_id]
        rows = self._fetch_rows(query, tuple(params))
        payloads = self._build_jobs_payloads(rows)
        self.redis_service.set_with_expiration(
            cache_key,
            payloads,
            expiration=self._JOBS_LIST_CACHE_TTL_SECONDS,
        )
        return payloads

    def count_due_jobs(self, force_all: bool = True) -> int:
        """Return how many jobs are currently eligible for processing."""
        now = datetime.now(UTC)
        if force_all:
            rows = self._fetch_rows(
                "SELECT COUNT(*) AS total FROM ai_image_jobs "
                "WHERE status IN ('pending', 'processing', 'partial')"
            )
        else:
            rows = self._fetch_rows(
                """
                SELECT COUNT(*) AS total
                FROM ai_image_jobs
                WHERE status IN ('pending', 'processing', 'partial')
                  AND scheduled_for <= ?
                """,
                (now,),
            )
        return int(rows[0]["total"]) if rows else 0

    def get_job(self, job_id: str, user_id: str) -> dict[str, Any]:
        """Get one job by ID."""
        job = self._get_job_record(job_id)
        if not job:
            raise ValueError("AI image job not found")
        return self._build_job_payload(job_id)

    def _store_generated_result(
        self,
        job: dict[str, Any],
        result: dict[str, Any],
        image_data_url: str,
    ) -> tuple[str, int, int]:
        """Persist a generated result to storage and return URL plus dimensions."""
        _, decoded_bytes = validate_base64_image(image_data_url)
        resized_bytes, width, height = self._resize_generated_image(decoded_bytes)
        webp_bytes = self._convert_to_webp(resized_bytes)
        timestamp = int(datetime.now(UTC).timestamp() * 1000)
        storage_path = (
            f"ai-batch/{job['id']}/{result['prompt_id']}/{result['model_key']}_{timestamp}.webp"
        )
        image_base64 = f"data:image/webp;base64,{base64.b64encode(webp_bytes).decode('utf-8')}"
        storage_url = self.firebase_manager.upload_file_from_base64(
            image_base64,
            storage_path,
            "image/webp",
            bucket_name=settings.FIREBASE_GALLERY_BUCKET,
        )
        if not storage_url:
            raise ValueError("Failed to store generated image")
        return storage_url, width, height

    def _complete_result_from_image_data(
        self,
        job: dict[str, Any],
        result: dict[str, Any],
        image_data_url: str,
        external_request_id: str | None = None,
    ) -> None:
        """Persist a completed image result and update the row."""
        storage_url, width, height = self._store_generated_result(job, result, image_data_url)
        now = datetime.now(UTC)
        self._execute(
            """
            UPDATE ai_image_results
            SET status = ?, storage_url = ?, storage_path = ?, source_content_type = ?,
                width = ?, height = ?, completed_at = ?, updated_at = ?, error_message = ?,
                external_request_id = COALESCE(?, external_request_id)
            WHERE id = ?
            """,
            (
                "completed",
                storage_url,
                storage_url,
                "image/webp",
                width,
                height,
                now,
                now,
                None,
                external_request_id,
                result["id"],
            ),
        )

    def _mark_result_failed(
        self,
        result_id: str,
        message: str,
        *,
        status: str = "failed",
        external_request_id: str | None = None,
    ) -> None:
        """Persist a failed or cancelled result state."""
        now = datetime.now(UTC)
        self._execute(
            """
            UPDATE ai_image_results
            SET status = ?, error_message = ?, updated_at = ?, completed_at = ?,
                external_request_id = COALESCE(?, external_request_id)
            WHERE id = ?
            """,
            (status, message, now, now, external_request_id, result_id),
        )

    def _set_results_status_for_batch(
        self,
        result_ids: list[str],
        status: str,
        *,
        external_batch_id: str | None = None,
        error_message: str | None = None,
    ) -> None:
        """Bulk update batch-submitted result rows."""
        now = datetime.now(UTC)
        statements: list[tuple[str, tuple[Any, ...]]] = []
        for result_id in result_ids:
            statements.append(
                (
                    """
                    UPDATE ai_image_results
                    SET status = ?,
                        updated_at = ?,
                        error_message = ?,
                        external_batch_id = COALESCE(?, external_batch_id)
                    WHERE id = ?
                    """,
                    (status, now, error_message, external_batch_id, result_id),
                )
            )
        if statements:
            self._execute_many(statements)

    def _result_rows_for_job_and_provider(self, job_id: str, provider: str) -> list[dict[str, Any]]:
        """Return joined result/prompt rows for a single provider and job."""
        return self._fetch_rows(
            """
            SELECT
                r.*,
                p.prompt_text
            FROM ai_image_results r
            JOIN ai_image_prompts p ON p.id = r.prompt_id
            WHERE r.job_id = ?
              AND r.provider = ?
            ORDER BY p.sort_order ASC, r.created_at ASC
            """,
            (job_id, provider),
        )

    def _openai_batch_body(self, job: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        """Build one OpenAI batch request body for an image edit."""
        body: dict[str, Any] = {
            "model": result["model_name"],
            "images": [
                {
                    "image_url": job["source_image_base64"],
                }
            ],
            "prompt": self._build_prompt(result["prompt_text"]),
            "size": "1024x1024",
            "quality": "high",
        }
        if result["model_name"] != "gpt-image-2":
            body["input_fidelity"] = "high"
        return body

    def _submit_openai_batches_for_job(self, job: dict[str, Any]) -> int:
        """Submit all pending OpenAI renders for one job to the OpenAI Batch API."""
        results = [
            row
            for row in self._result_rows_for_job_and_provider(job["id"], "openai")
            if row["status"] == "pending"
        ]
        if not results:
            return 0

        api_key = self._job_provider_api_key(job["id"], "openai")
        results_by_model: dict[str, list[dict[str, Any]]] = {}
        for result in results:
            results_by_model.setdefault(result["model_name"], []).append(result)

        now = datetime.now(UTC)
        batch_ids: dict[str, str] = {}
        statuses: dict[str, str] = {}
        input_file_ids: dict[str, str] = {}
        statements: list[tuple[str, tuple[Any, ...]]] = []
        total_submitted = 0

        def _submit_one_model(
            model_name: str, model_results: list[dict[str, Any]]
        ) -> tuple[str, str, str, int, list[tuple[str, tuple[Any, ...]]]]:
            payload_bytes = (
                "\n".join(
                    json.dumps(
                        {
                            "custom_id": result["id"],
                            "method": "POST",
                            "url": "/v1/images/edits",
                            "body": self._openai_batch_body(job, result),
                        },
                        separators=(",", ":"),
                    )
                    for result in model_results
                )
            ).encode("utf-8")

            upload_response = requests.post(
                "https://api.openai.com/v1/files",
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": ("ai-image-batch.jsonl", payload_bytes, "application/jsonl")},
                data={"purpose": "batch"},
                timeout=180,
            )
            self._raise_for_status_with_details(upload_response, "OpenAI batch file upload")
            input_file = upload_response.json()
            input_file_id = input_file["id"]

            create_response = requests.post(
                "https://api.openai.com/v1/batches",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "input_file_id": input_file_id,
                    "endpoint": "/v1/images/edits",
                    "completion_window": "24h",
                    "metadata": {
                        "job_id": job["id"],
                        "provider": "openai",
                        "product_sku": job.get("product_sku") or "",
                        "model_name": model_name,
                    },
                },
                timeout=180,
            )
            self._raise_for_status_with_details(create_response, "OpenAI batch creation")
            batch_payload = create_response.json()
            batch_id = batch_payload["id"]
            batch_key = self._slugify_model_key("openai", model_name)
            model_statements = [
                (
                    """
                    UPDATE ai_image_results
                    SET status = ?,
                        updated_at = ?,
                        external_batch_id = ?,
                        external_request_id = ?,
                        error_message = NULL
                    WHERE id = ?
                    """,
                    ("submitted", now, batch_id, result["id"], result["id"]),
                )
                for result in model_results
            ]
            return batch_key, batch_id, input_file_id, len(model_results), model_statements

        max_workers = max(1, len(results_by_model))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(_submit_one_model, model_name, model_results): model_name
                for model_name, model_results in results_by_model.items()
            }
            for future in as_completed(futures):
                batch_key, batch_id, input_file_id, submitted_count, model_statements = (
                    future.result()
                )
                batch_ids[batch_key] = batch_id
                statuses[batch_key] = "submitted"
                input_file_ids[batch_key] = input_file_id
                total_submitted += submitted_count
                statements.extend(model_statements)

        statements.append(
            (
                """
                UPDATE ai_image_jobs
                SET status = ?,
                    submitted_at = COALESCE(submitted_at, ?),
                    updated_at = ?,
                    last_error = NULL
                WHERE id = ?
                """,
                ("submitted", now, now, job["id"]),
            )
        )
        self._execute_many(statements)
        self._update_job_batch_tracking(
            job,
            "openai",
            batch_ids=batch_ids,
            statuses=statuses,
            input_file_ids=input_file_ids,
        )
        return total_submitted

    def _gemini_inline_request(self, job: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        """Build one Gemini inline batch request."""
        content_type, _ = validate_base64_image(job["source_image_base64"])
        encoded = job["source_image_base64"].split(",", 1)[1]
        return {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": self._build_prompt(result["prompt_text"])},
                        {
                            "inline_data": {
                                "mime_type": content_type,
                                "data": encoded,
                            }
                        },
                    ],
                }
            ],
            "generation_config": {
                "response_modalities": ["TEXT", "IMAGE"],
            },
        }

    def _submit_gemini_batches_for_job(self, job: dict[str, Any]) -> int:
        """Submit all pending (or previously denied) Gemini renders for one job."""
        now = datetime.now(UTC)
        if self._gemini_denied_until and now < self._gemini_denied_until:
            return 0
        if self._gemini_circuit_tripped:
            return 0

        results = [
            row
            for row in self._result_rows_for_job_and_provider(job["id"], "gemini")
            if row["status"] in ("pending", "denied")
        ]
        if not results:
            return 0

        api_key = self._job_provider_api_key(job["id"], "gemini")
        results_by_model: dict[str, list[dict[str, Any]]] = {}
        for result in results:
            results_by_model.setdefault(result["model_name"], []).append(result)

        now = datetime.now(UTC)
        batch_ids: dict[str, str] = {}
        statuses: dict[str, str] = {}
        total_submitted = 0
        statements: list[tuple[str, tuple[Any, ...]]] = []

        def _submit_one_model(
            model_name: str, model_results: list[dict[str, Any]]
        ) -> tuple[str, str, str, int, list[tuple[str, tuple[Any, ...]]]]:
            response = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:batchGenerateContent",
                headers={
                    "x-goog-api-key": api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "batch": {
                        "display_name": (
                            f"ai-image-job-{job['id']}-"
                            f"{self._slugify_model_key('gemini', model_name)}"
                        ),
                        "input_config": {
                            "requests": {
                                "requests": [
                                    {
                                        "request": self._gemini_inline_request(job, result),
                                        "metadata": {"result_id": result["id"]},
                                    }
                                    for result in model_results
                                ]
                            }
                        },
                    }
                },
                timeout=180,
            )
            if response.status_code == 403 and "PERMISSION_DENIED" in response.text:
                denied_at = datetime.now(UTC)
                self._execute_many(
                    [
                        (
                            "UPDATE ai_image_results "
                            "SET status = 'denied', updated_at = ?, error_message = ? WHERE id = ?",
                            (denied_at, "GCP PERMISSION_DENIED: billing suspended", r["id"]),
                        )
                        for r in model_results
                    ]
                )
                self._gemini_circuit_tripped = True
                self._gemini_denied_until = self._next_batch_schedule()
                logger.warning(
                    "Gemini PERMISSION_DENIED — skipping Gemini until %s, %d results marked denied",
                    self._gemini_denied_until,
                    len(model_results),
                )
            self._raise_for_status_with_details(
                response,
                f"Gemini batch creation ({model_name})",
            )
            batch_payload = response.json()
            batch_name = str(batch_payload.get("name") or "")
            if not batch_name:
                raise ValueError(
                    f"Gemini batch creation ({model_name}) did not return a batch name"
                )

            batch_key = self._slugify_model_key("gemini", model_name)
            batch_status = str(
                batch_payload.get("state")
                or batch_payload.get("metadata", {}).get("state")
                or "BATCH_STATE_PENDING"
            )
            model_statements = [
                (
                    """
                    UPDATE ai_image_results
                    SET status = ?,
                        updated_at = ?,
                        external_batch_id = ?,
                        external_request_id = ?,
                        error_message = NULL
                    WHERE id = ?
                    """,
                    ("submitted", now, batch_name, result["id"], result["id"]),
                )
                for result in model_results
            ]
            return batch_key, batch_name, batch_status, len(model_results), model_statements

        for model_name, model_results in results_by_model.items():
            if self._gemini_circuit_tripped:
                break
            batch_key, batch_name, batch_status, submitted_count, model_statements = (
                _submit_one_model(model_name, model_results)
            )
            batch_ids[batch_key] = batch_name
            statuses[batch_key] = batch_status
            total_submitted += submitted_count
            statements.extend(model_statements)

        if statements:
            self._execute_many(statements)

        self._execute(
            """
            UPDATE ai_image_jobs
            SET status = ?,
                submitted_at = COALESCE(submitted_at, ?),
                updated_at = ?,
                last_error = NULL
            WHERE id = ?
            """,
            ("submitted", now, now, job["id"]),
        )
        self._update_job_batch_tracking(job, "gemini", batch_ids=batch_ids, statuses=statuses)
        return total_submitted

    def _refresh_job_status(self, job_id: str) -> None:
        """Recalculate aggregate job and prompt statuses from result rows."""
        job = self._get_job_record(job_id)
        if not job:
            return

        prompts = self._fetch_rows("SELECT id FROM ai_image_prompts WHERE job_id = ?", (job_id,))
        prompt_statuses: list[str] = []
        now = datetime.now(UTC)

        with db_manager.get_connection() as conn:
            cursor = conn.cursor()
            for prompt in prompts:
                rows = self._fetch_rows(
                    "SELECT status FROM ai_image_results WHERE prompt_id = ?",
                    (prompt["id"],),
                )
                statuses = {row["status"] for row in rows}
                if not statuses or statuses <= {"pending", "denied"}:
                    prompt_status = "pending"
                elif statuses <= {"submitted", "processing"}:
                    prompt_status = "submitted"
                elif "completed" in statuses and statuses - {"completed", "rejected"} == set():
                    prompt_status = "completed"
                elif statuses <= {"failed", "rejected"}:
                    prompt_status = "failed"
                elif "cancelled" in statuses and "completed" not in statuses:
                    prompt_status = "cancelled"
                else:
                    prompt_status = "partial"
                prompt_statuses.append(prompt_status)
                cursor.execute(
                    "UPDATE ai_image_prompts SET status = ?, updated_at = ? WHERE id = ?",
                    (prompt_status, now, prompt["id"]),
                )

            if prompt_statuses and all(status == "completed" for status in prompt_statuses):
                job_status = "completed"
                completed_at = now
            elif prompt_statuses and all(status == "cancelled" for status in prompt_statuses):
                job_status = "cancelled"
                completed_at = now
            elif any(status in {"completed", "partial"} for status in prompt_statuses):
                job_status = "partial"
                completed_at = None
            elif any(status == "submitted" for status in prompt_statuses):
                job_status = "submitted"
                completed_at = None
            elif any(status == "failed" for status in prompt_statuses):
                job_status = "failed"
                completed_at = now
            else:
                job_status = "pending"
                completed_at = None

            cursor.execute(
                """
                UPDATE ai_image_jobs
                SET status = ?, completed_at = COALESCE(?, completed_at), updated_at = ?
                WHERE id = ?
                """,
                (job_status, completed_at, now, job_id),
            )
            conn.commit()

        self._invalidate_jobs_cache(job["user_id"], job.get("product_sku"))

    def process_due_jobs(self, force_all: bool = True) -> int:
        """Submit all due jobs to provider batch endpoints."""
        self._gemini_circuit_tripped = False  # reset at start of every cycle
        now = datetime.now(UTC)
        if force_all:
            jobs = self._fetch_rows(
                "SELECT * FROM ai_image_jobs "
                "WHERE status IN ('pending', 'processing', 'partial', 'submitted') "
                "ORDER BY created_at ASC"
            )
        else:
            jobs = self._fetch_rows(
                """
                SELECT * FROM ai_image_jobs
                WHERE status IN ('pending', 'processing', 'partial', 'submitted')
                  AND scheduled_for <= ?
                ORDER BY created_at ASC
                """,
                (now,),
            )

        processed = 0
        for job in jobs:
            if job["status"] == "cancelled":
                continue
            submitted_for_job = 0
            errors: list[str] = []

            with ThreadPoolExecutor(max_workers=2) as executor:
                future_to_provider = {
                    executor.submit(self._submit_openai_batches_for_job, job): "OpenAI",
                    executor.submit(self._submit_gemini_batches_for_job, job): "Gemini",
                }
                for future in as_completed(future_to_provider):
                    provider = future_to_provider[future]
                    try:
                        submitted_for_job += future.result()
                    except Exception as exc:
                        logger.error(
                            "%s batch submission failed for job %s: %s",
                            provider,
                            job["id"],
                            exc,
                        )
                        errors.append(f"{provider}: {exc}")

            if errors:
                self._execute(
                    "UPDATE ai_image_jobs SET last_error = ?, updated_at = ? WHERE id = ?",
                    (" | ".join(errors), datetime.now(UTC), job["id"]),
                )

            self._refresh_job_status(job["id"])
            if submitted_for_job:
                processed += 1

        return processed

    def _run_manual_processing(self, force_all: bool) -> None:
        """Execute one non-blocking processing cycle in the background."""
        try:
            self._run_processing_cycle(force_all=force_all)
        except Exception as exc:
            logger.error("Manual AI image processing run failed: %s", exc)

    def submit_due_jobs_processing(self, force_all: bool = True) -> bool:
        """Start a background processing run and return immediately."""
        with self._manual_run_lock:
            if self._manual_run_thread and self._manual_run_thread.is_alive():
                return False

            self._manual_run_thread = threading.Thread(
                target=self._run_manual_processing,
                args=(force_all,),
                name="ai-image-manual-run",
                daemon=True,
            )
            self._manual_run_thread.start()
            return True

    def _run_processing_cycle(self, force_all: bool) -> None:
        """Run one submit + poll cycle."""
        self.process_due_jobs(force_all=force_all)
        self.poll_openai_batches()
        self.poll_gemini_batches()

    def _openai_result_rows_by_batch(self) -> dict[str, list[dict[str, Any]]]:
        rows = self._fetch_rows(
            """
            SELECT r.*, p.prompt_text, j.source_image_base64, j.id AS job_id, j.product_sku
            FROM ai_image_results r
            JOIN ai_image_prompts p ON p.id = r.prompt_id
            JOIN ai_image_jobs j ON j.id = r.job_id
            WHERE r.provider = 'openai'
              AND r.status IN ('submitted', 'processing')
              AND r.external_batch_id IS NOT NULL
            ORDER BY r.created_at ASC
            """
        )
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(row["external_batch_id"], []).append(row)
        return grouped

    def _fetch_openai_batch_output(self, api_key: str, file_id: str) -> list[dict[str, Any]]:
        response = requests.get(
            f"https://api.openai.com/v1/files/{file_id}/content",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=180,
        )
        self._raise_for_status_with_details(response, "OpenAI batch output download")
        entries: list[dict[str, Any]] = []
        for line in response.text.splitlines():
            line = line.strip()
            if line:
                entries.append(json.loads(line))
        return entries

    def _fetch_openai_batch_error_text(self, api_key: str, file_id: str) -> str:
        """Download the raw OpenAI batch error file content."""
        response = requests.get(
            f"https://api.openai.com/v1/files/{file_id}/content",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=180,
        )
        self._raise_for_status_with_details(response, "OpenAI batch error download")
        return response.text[:4000]

    def _openai_batch_failure_message(self, api_key: str, batch_payload: dict[str, Any]) -> str:
        """Build a useful failure message from OpenAI batch metadata."""
        status = str(batch_payload.get("status") or "failed")
        parts: list[str] = [f"OpenAI batch ended with status {status}"]

        errors = batch_payload.get("errors")
        if errors:
            try:
                parts.append(json.dumps(errors, ensure_ascii=False))
            except TypeError:
                parts.append(str(errors))

        error_file_id = batch_payload.get("error_file_id")
        if error_file_id:
            parts.append(f"error_file_id={error_file_id}")
            try:
                error_text = self._fetch_openai_batch_error_text(api_key, str(error_file_id))
                if error_text.strip():
                    parts.append(error_text.strip())
            except Exception as exc:
                logger.warning(
                    "Failed to fetch OpenAI batch error file %s: %s",
                    error_file_id,
                    exc,
                )
                parts.append(f"Failed to download error file: {exc}")

        return " | ".join(part for part in parts if part)

    def _openai_body_to_image_data_url(self, body: dict[str, Any]) -> str:
        # Responses API format (gpt-image-2): output[] contains image_generation_call items
        for item in body.get("output") or []:
            if item.get("type") == "image_generation_call":
                result = item.get("result")
                if result:
                    return f"data:image/png;base64,{result}"

        # Images API format (gpt-image-1.x): data[] contains b64_json or url
        data = body.get("data") or []
        if not data:
            raise ValueError("OpenAI batch response did not return image data")
        first_result = data[0]
        image_b64 = first_result.get("b64_json")
        if image_b64:
            return f"data:image/png;base64,{image_b64}"
        image_url = first_result.get("url")
        if image_url:
            image_response = requests.get(image_url, timeout=60)
            self._raise_for_status_with_details(image_response, "OpenAI batch image download")
            encoded = base64.b64encode(image_response.content).decode("utf-8")
            return (
                f"data:{image_response.headers.get('Content-Type', 'image/png')};base64,{encoded}"
            )
        raise ValueError("OpenAI batch response did not return b64_json or url")

    def poll_openai_batches(self) -> int:
        """Poll submitted OpenAI batches and materialize completed image results."""
        processed_batches = 0
        for batch_id, rows in self._openai_result_rows_by_batch().items():
            job = self._get_job_record(rows[0]["job_id"])
            if not job:
                continue

            api_key = self._job_provider_api_key(job["id"], "openai")
            response = requests.get(
                f"https://api.openai.com/v1/batches/{batch_id}",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=60,
            )
            self._raise_for_status_with_details(response, "OpenAI batch status")
            batch_payload = response.json()
            batch_status = str(batch_payload.get("status") or "submitted")
            batch_key = self._slugify_model_key("openai", rows[0]["model_name"])
            output_file_ids: dict[str, str] | None = None
            if batch_payload.get("output_file_id"):
                output_file_ids = {batch_key: str(batch_payload["output_file_id"])}
            elif batch_payload.get("error_file_id"):
                output_file_ids = {batch_key: str(batch_payload["error_file_id"])}

            if output_file_ids:
                self._update_job_batch_tracking(
                    job,
                    "openai",
                    statuses={batch_key: batch_status},
                    output_file_ids=output_file_ids,
                )
            else:
                self._update_job_batch_tracking(job, "openai", statuses={batch_key: batch_status})

            if batch_status in {"validating", "in_progress", "finalizing"}:
                self._set_results_status_for_batch([row["id"] for row in rows], "processing")
                self._refresh_job_status(job["id"])
                continue

            if batch_status == "completed":
                output_file_id = batch_payload.get("output_file_id")
                if not output_file_id:
                    error_detail = "OpenAI batch completed without an output file"
                    error_file_id = batch_payload.get("error_file_id")
                    if error_file_id:
                        try:
                            error_text = self._fetch_openai_batch_error_text(
                                api_key, str(error_file_id)
                            )
                            if error_text.strip():
                                logger.error(
                                    "OpenAI batch %s error file: %s", batch_id, error_text.strip()
                                )
                                error_detail = f"{error_detail} | {error_text.strip()}"
                        except Exception as exc:
                            logger.warning(
                                "Failed to fetch OpenAI batch error file %s: %s",
                                error_file_id,
                                exc,
                            )
                    for row in rows:
                        self._mark_result_failed(row["id"], error_detail)
                    self._refresh_job_status(job["id"])
                    processed_batches += 1
                    continue

                output_entries = self._fetch_openai_batch_output(api_key, output_file_id)
                rows_by_result_id = {row["id"]: row for row in rows}
                handled_result_ids: set[str] = set()
                for entry in output_entries:
                    result_id = entry.get("custom_id")
                    if not result_id or result_id not in rows_by_result_id:
                        continue
                    handled_result_ids.add(result_id)
                    row = rows_by_result_id[result_id]
                    error = entry.get("error")
                    if error:
                        self._mark_result_failed(
                            result_id,
                            json.dumps(error),
                            external_request_id=entry.get("id"),
                        )
                        continue

                    response_payload = entry.get("response") or {}
                    status_code = int(response_payload.get("status_code") or 0)
                    request_id = response_payload.get("request_id") or entry.get("id")
                    if status_code >= 400:
                        self._mark_result_failed(
                            result_id,
                            json.dumps(response_payload.get("body") or response_payload),
                            external_request_id=request_id,
                        )
                        continue

                    try:
                        image_data_url = self._openai_body_to_image_data_url(
                            response_payload.get("body") or {}
                        )
                        self._complete_result_from_image_data(
                            job,
                            row,
                            image_data_url,
                            external_request_id=request_id,
                        )
                    except Exception as exc:
                        self._mark_result_failed(
                            result_id,
                            str(exc),
                            external_request_id=request_id,
                        )

                for row in rows:
                    if row["id"] not in handled_result_ids:
                        self._mark_result_failed(
                            row["id"],
                            "OpenAI batch completed without a response entry",
                        )

                self._refresh_job_status(job["id"])
                processed_batches += 1
                continue

            terminal_status = "cancelled" if batch_status == "cancelled" else "failed"
            failure_message = self._openai_batch_failure_message(api_key, batch_payload)
            for row in rows:
                self._mark_result_failed(
                    row["id"],
                    failure_message,
                    status=terminal_status,
                )
            self._execute(
                "UPDATE ai_image_jobs SET last_error = ?, updated_at = ? WHERE id = ?",
                (failure_message, datetime.now(UTC), job["id"]),
            )
            self._refresh_job_status(job["id"])
            processed_batches += 1

        return processed_batches

    def _gemini_result_rows_by_batch(self) -> dict[str, list[dict[str, Any]]]:
        rows = self._fetch_rows(
            """
            SELECT r.*, p.prompt_text, j.source_image_base64, j.id AS job_id, j.product_sku
            FROM ai_image_results r
            JOIN ai_image_prompts p ON p.id = r.prompt_id
            JOIN ai_image_jobs j ON j.id = r.job_id
            WHERE r.provider = 'gemini'
              AND r.status IN ('submitted', 'processing')
              AND r.external_batch_id IS NOT NULL
            ORDER BY r.created_at ASC
            """
        )
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(row["external_batch_id"], []).append(row)
        return grouped

    def _gemini_response_to_image_data_url(self, response_payload: dict[str, Any]) -> str:
        candidates = response_payload.get("candidates") or []
        for candidate in candidates:
            content = candidate.get("content") or {}
            for part in content.get("parts") or []:
                inline_data = part.get("inlineData") or part.get("inline_data")
                if inline_data and inline_data.get("data"):
                    mime_type = (
                        inline_data.get("mimeType") or inline_data.get("mime_type") or "image/png"
                    )
                    return f"data:{mime_type};base64,{inline_data['data']}"
        raise ValueError("Gemini batch response did not return inline image data")

    def poll_gemini_batches(self) -> int:
        """Poll submitted Gemini batches and materialize completed image results."""
        processed_batches = 0
        for batch_name, rows in self._gemini_result_rows_by_batch().items():
            job = self._get_job_record(rows[0]["job_id"])
            if not job:
                continue

            api_key = self._job_provider_api_key(job["id"], "gemini")
            response = requests.get(
                f"https://generativelanguage.googleapis.com/v1beta/{batch_name}",
                headers={"x-goog-api-key": api_key},
                timeout=60,
            )
            self._raise_for_status_with_details(response, "Gemini batch status")
            batch_payload = response.json()
            metadata = batch_payload.get("metadata") or {}
            batch_state = str(
                batch_payload.get("state")
                or metadata.get("state")
                or batch_payload.get("response", {}).get("state")
                or "BATCH_STATE_PENDING"
            )
            batch_key = self._slugify_model_key("gemini", rows[0]["model_name"])
            self._update_job_batch_tracking(job, "gemini", statuses={batch_key: batch_state})

            if batch_state in {"BATCH_STATE_PENDING", "BATCH_STATE_RUNNING"}:
                self._set_results_status_for_batch([row["id"] for row in rows], "processing")
                self._refresh_job_status(job["id"])
                continue

            if batch_state == "BATCH_STATE_SUCCEEDED":
                response_items = (
                    batch_payload.get("response", {})
                    .get("inlinedResponses", {})
                    .get("inlinedResponses", [])
                )
                rows_by_result_id = {row["id"]: row for row in rows}
                handled_result_ids: set[str] = set()
                for item in response_items:
                    item_metadata = item.get("metadata") or {}
                    result_id = item_metadata.get("result_id")
                    if not result_id or result_id not in rows_by_result_id:
                        continue
                    handled_result_ids.add(result_id)
                    row = rows_by_result_id[result_id]
                    if item.get("error"):
                        self._mark_result_failed(result_id, json.dumps(item["error"]))
                        continue
                    try:
                        image_data_url = self._gemini_response_to_image_data_url(
                            item.get("response") or {}
                        )
                        self._complete_result_from_image_data(job, row, image_data_url)
                    except Exception as exc:
                        self._mark_result_failed(result_id, str(exc))

                for row in rows:
                    if row["id"] not in handled_result_ids:
                        self._mark_result_failed(
                            row["id"],
                            "Gemini batch completed without a response entry",
                        )

                self._refresh_job_status(job["id"])
                processed_batches += 1
                continue

            terminal_status = "cancelled" if batch_state == "BATCH_STATE_CANCELLED" else "failed"
            for row in rows:
                self._mark_result_failed(
                    row["id"],
                    f"Gemini batch ended with state {batch_state}",
                    status=terminal_status,
                )
            self._refresh_job_status(job["id"])
            processed_batches += 1

        return processed_batches

    def _fetch_result_or_raise(self, result_id: str) -> dict[str, Any]:
        rows = self._fetch_rows("SELECT * FROM ai_image_results WHERE id = ?", (result_id,))
        if not rows:
            raise ValueError("AI image result not found")
        return rows[0]

    def select_result(
        self,
        job_id: str,
        result_id: str,
        user_id: str,
        filename: str | None = None,
        alt_text: str | None = None,
    ) -> dict[str, Any]:
        """Save one completed job result into the media library."""
        job = self.get_job(job_id, user_id)
        result = self._fetch_result_or_raise(result_id)
        if result["job_id"] != job_id:
            raise ValueError("AI image result not found for this job")
        if result["status"] != "completed" or not result.get("storage_url"):
            raise ValueError("AI image result is not ready yet")

        response = requests.get(result["storage_url"], timeout=60)
        response.raise_for_status()
        resized_bytes, _, _ = self._resize_generated_image(response.content)
        webp_bytes = self._convert_to_webp(resized_bytes)

        image_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        final_filename = (
            filename or f"ai-selected/{result['model_key']}_{int(now.timestamp() * 1000)}.webp"
        )
        if not final_filename.endswith(".webp"):
            final_filename = f"{final_filename.rsplit('.', 1)[0]}.webp"

        uploaded_image_url = self.firebase_manager.upload_file_from_base64(
            f"data:image/webp;base64,{base64.b64encode(webp_bytes).decode('utf-8')}",
            final_filename,
            "image/webp",
            bucket_name=settings.FIREBASE_GALLERY_BUCKET,
        )
        if not uploaded_image_url:
            raise ValueError("Failed to save selected AI image")

        image_data = {
            "id": image_id,
            "filename": final_filename.split("/")[-1],
            "size": len(webp_bytes),
            "alt_text": alt_text,
            "url": uploaded_image_url,
            "shopify_image_id": None,
            "created_at": now,
        }
        self.firebase_service.add_image(image_data)
        self.redis_service.set_image(image_id, image_data)

        self._execute_many(
            [
                (
                    (
                        "UPDATE ai_image_jobs "
                        "SET selected_result_id = ?, updated_at = ? WHERE id = ?"
                    ),
                    (result_id, now, job_id),
                ),
                (
                    ("UPDATE ai_image_results SET selected_at = ?, updated_at = ? WHERE id = ?"),
                    (now, now, result_id),
                ),
            ]
        )
        self._invalidate_jobs_cache(user_id, job.get("product_sku"))

        return image_data

    def cancel_job(self, job_id: str, user_id: str) -> dict[str, Any]:
        """Cancel a queued or in-progress job."""
        job = self.get_job(job_id, user_id)
        now = datetime.now(UTC)
        self._execute_many(
            [
                (
                    (
                        "UPDATE ai_image_jobs "
                        "SET status = ?, completed_at = ?, updated_at = ? WHERE id = ?"
                    ),
                    ("cancelled", now, now, job_id),
                ),
                (
                    """
                    UPDATE ai_image_prompts
                    SET status = ?, updated_at = ?
                    WHERE job_id = ? AND status IN ('pending', 'submitted', 'processing')
                    """,
                    ("cancelled", now, job_id),
                ),
                (
                    """
                    UPDATE ai_image_results
                    SET status = ?, updated_at = ?, completed_at = ?
                    WHERE job_id = ? AND status IN ('pending', 'submitted', 'processing')
                    """,
                    ("cancelled", now, now, job_id),
                ),
            ]
        )
        self._invalidate_jobs_cache(user_id, job.get("product_sku"))
        return self._build_job_payload(job_id)

    def reject_result(self, job_id: str, result_id: str, user_id: str) -> dict[str, Any]:
        """Reject a completed result and remove its stored artifact."""
        _ = self.get_job(job_id, user_id)
        result = self._fetch_result_or_raise(result_id)
        if result["job_id"] != job_id:
            raise ValueError("AI image result not found for this job")
        if result.get("storage_url"):
            self.firebase_manager.delete_file_by_url(result["storage_url"])

        now = datetime.now(UTC)
        self._execute(
            """
            UPDATE ai_image_results
            SET status = ?,
                storage_url = NULL,
                storage_path = NULL,
                updated_at = ?,
                completed_at = ?,
                error_message = NULL
            WHERE id = ?
            """,
            ("rejected", now, now, result_id),
        )
        self._refresh_job_status(job_id)
        return self._build_job_payload(job_id)

    def delete_job(self, job_id: str, user_id: str) -> None:
        """Delete a finished or cancelled job and any stored render artifacts."""
        job = self.get_job(job_id, user_id)
        if job["status"] not in {"completed", "cancelled", "failed", "partial"}:
            raise ValueError("Only finished or cancelled jobs can be deleted")

        for prompt in job["prompts"]:
            for result in prompt["results"]:
                if result.get("storage_url"):
                    self.firebase_manager.delete_file_by_url(result["storage_url"])

        self._execute("DELETE FROM ai_image_jobs WHERE id = ?", (job_id,))
        self._job_key_overrides.pop(job_id, None)
        self._invalidate_jobs_cache(user_id, job.get("product_sku"))

    def delete_jobs_for_product(self, product_sku: str) -> None:
        """Delete all jobs (and Firebase render artifacts) for a product SKU.

        Called when a product is deleted so orphaned jobs and stored images
        don't accumulate in the database and storage bucket.
        """
        rows = self._fetch_rows(
            "SELECT id FROM ai_image_jobs WHERE product_sku = ?", (product_sku,)
        )
        for row in rows:
            job_id = row["id"]
            results = self._fetch_rows(
                "SELECT storage_url FROM ai_image_results "
                "WHERE job_id = ? AND storage_url IS NOT NULL",
                (job_id,),
            )
            for result in results:
                try:
                    self.firebase_manager.delete_file_by_url(result["storage_url"])
                except Exception as exc:
                    logger.warning(
                        "Failed to delete AI render artifact %s: %s", result["storage_url"], exc
                    )
            self._job_key_overrides.pop(job_id, None)

        if rows:
            self._execute("DELETE FROM ai_image_jobs WHERE product_sku = ?", (product_sku,))
            logger.info("Deleted %d AI image job(s) for product %s", len(rows), product_sku)

    def _background_loop(self) -> None:
        """Background loop that submits due jobs and polls provider batches."""
        while not self._stop_event.is_set():
            try:
                self._run_processing_cycle(force_all=False)
            except Exception as exc:
                logger.error("AI image background processor failed: %s", exc)
            if self._stop_event.wait(settings.AI_IMAGE_BATCH_POLL_INTERVAL_SECONDS):
                break

    def start_background_processor(self) -> None:
        """Start a lightweight background loop when enabled."""
        if not settings.AI_IMAGE_BATCH_AUTO_PROCESS:
            logger.info("AI image background processor is disabled")
            return
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        self._worker_thread = threading.Thread(
            target=self._background_loop,
            name="ai-image-batch-processor",
            daemon=True,
        )
        self._worker_thread.start()
        logger.info(
            "AI image background processor started (immediate run, poll interval: %s seconds)",
            settings.AI_IMAGE_BATCH_POLL_INTERVAL_SECONDS,
        )

    async def stop_background_processor(self) -> None:
        """Stop the background loop cleanly."""
        self._stop_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=2)
        self._worker_thread = None


ai_image_batch_service = AIImageBatchService()
