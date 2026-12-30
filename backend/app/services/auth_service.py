import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from typing import Any

from fastapi import Depends, Header, HTTPException, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from app.config.settings import settings

logger = logging.getLogger(__name__)

SAFE_USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_RUNTIME_FALLBACK_SECRET = secrets.token_urlsafe(32)


def get_jwt_secret() -> str:
    if settings.JWT_SECRET and settings.JWT_SECRET.strip():
        return settings.JWT_SECRET.strip()
    return _RUNTIME_FALLBACK_SECRET


def get_public_auth_config() -> dict[str, Any]:
    client_id = (settings.GOOGLE_CLIENT_ID or "").strip() or None
    return {
        "google_auth_enabled": bool(client_id),
        "google_client_id": client_id,
    }


def verify_google_credential_and_issue_session(credential: str) -> dict[str, Any]:
    client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured yet. Set GOOGLE_CLIENT_ID in backend environment variables.",
        )

    cleaned_credential = (credential or "").strip()
    if not cleaned_credential:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Google credential token.",
        )

    try:
        id_info = google_id_token.verify_oauth2_token(
            cleaned_credential,
            google_requests.Request(),
            client_id,
        )
    except Exception as exc:
        logger.warning("Google ID token verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google sign-in token.",
        ) from exc

    if not id_info.get("email_verified"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email must be verified.",
        )

    raw_user_id = str(id_info.get("sub") or "").strip()
    if not SAFE_USER_ID_PATTERN.match(raw_user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google user identifier.",
        )

    user_profile = {
        "user_id": raw_user_id,
        "email": id_info.get("email") or "",
        "name": id_info.get("name") or id_info.get("email") or "User",
        "picture": id_info.get("picture"),
    }

    if not settings.JWT_SECRET:
        logger.warning("JWT_SECRET is not set; using temporary runtime secret.")

    access_token = create_access_token(user_profile)
    return {
        "status": "success",
        "access_token": access_token,
        "token_type": "bearer",
        "user": user_profile,
    }


def create_access_token(user: dict[str, Any]) -> str:
    now = int(time.time())
    exp = now + max(1, int(settings.JWT_EXPIRE_HOURS)) * 3600

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user["user_id"],
        "email": user.get("email") or "",
        "name": user.get("name") or "User",
        "picture": user.get("picture"),
        "iat": now,
        "exp": exp,
    }

    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(get_jwt_secret().encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def decode_access_token(token: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session token format.",
        )

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64))
        if header.get("alg") != "HS256":
            raise ValueError("Unsupported JWT algorithm")

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(
            get_jwt_secret().encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            raise ValueError("Invalid signature")

        payload = json.loads(_b64url_decode(payload_b64))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or tampered session token.",
        ) from exc

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or time.time() >= exp:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )

    user_id = str(payload.get("sub") or "").strip()
    if not SAFE_USER_ID_PATTERN.match(user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier in session token.",
        )

    return {
        "user_id": user_id,
        "email": payload.get("email") or "",
        "name": payload.get("name") or "User",
        "picture": payload.get("picture"),
    }


def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in with Google.",
        )

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    return decode_access_token(token)


def require_user_id(current_user: dict[str, Any] = Depends(get_current_user)) -> str:
    return current_user["user_id"]


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))
