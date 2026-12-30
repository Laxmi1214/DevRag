from fastapi import APIRouter, Depends, Request

from app.services.auth_service import (
    get_current_user,
    get_public_auth_config,
    verify_google_credential_and_issue_session,
)
from app.services.rate_limit_service import enforce_rate_limit
from app.utils.schemas import GoogleAuthRequest

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/config")
async def auth_config() -> dict:
    return get_public_auth_config()


@router.post("/google")
async def sign_in_with_google(payload: GoogleAuthRequest, request: Request) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(scope="auth", identifier=client_ip, max_requests=20, window_seconds=60)
    return verify_google_credential_and_issue_session(payload.credential)


@router.get("/me")
async def auth_me(current_user: dict = Depends(get_current_user)) -> dict:
    return {
        "status": "success",
        "user": current_user,
    }
