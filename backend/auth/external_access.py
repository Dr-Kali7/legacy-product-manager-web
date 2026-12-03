"""
External access API key authentication utilities.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader

from models.external_access import ExternalAccessApiKeyResponse
from services.external_access_service import external_access_service

external_access_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def get_current_external_access_key(
    api_key: str | None = Depends(external_access_header),
) -> ExternalAccessApiKeyResponse:
    """Validate the current external access API key."""
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing external access API key",
        )

    key = external_access_service.authenticate_api_key(api_key)
    if not key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid external access API key",
        )

    external_access_service.mark_key_used(key.id)
    return key
