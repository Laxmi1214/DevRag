import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.storage_service import resolve_backend_path
from app.services.supabase_store import (
    is_supabase_enabled,
    pg_clear_active_source,
    pg_get_active_source,
    pg_set_active_source,
)

ACTIVE_SOURCE_STATE_FILE = "uploads/active_source.json"


def set_active_source(source: dict[str, Any], user_id: str | None = None) -> dict[str, Any]:
    if is_supabase_enabled() and user_id:
        return pg_set_active_source(source, user_id)

    active_source = {
        "upload_id": source["upload_id"],
        "source_type": source["source_type"],
        "source_name": source["source_name"],
        "filename": source.get("filename"),
        "url": source.get("url"),
        "chunk_filename": source.get("chunk_filename"),
        "user_id": user_id or source.get("user_id"),
        "activated_at": datetime.now(timezone.utc).isoformat(),
    }

    state_path = get_active_source_state_path(user_id)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(active_source, indent=2), encoding="utf-8")
    return active_source


def get_active_source(user_id: str | None = None) -> dict[str, Any] | None:
    if is_supabase_enabled() and user_id:
        return pg_get_active_source(user_id)

    state_path = get_active_source_state_path(user_id)

    if not state_path.exists():
        return None

    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def build_active_source_filter(user_id: str | None = None) -> dict[str, Any] | None:
    active_source = get_active_source(user_id)
    upload_id = active_source.get("upload_id") if active_source else None

    if user_id and upload_id:
        return {"$and": [{"user_id": user_id}, {"upload_id": upload_id}]}
    if user_id:
        return {"user_id": user_id}
    if upload_id:
        return {"upload_id": upload_id}
    return None


def clear_active_source(user_id: str | None = None) -> None:
    if is_supabase_enabled() and user_id:
        pg_clear_active_source(user_id)
        return

    state_path = get_active_source_state_path(user_id)
    state_path.unlink(missing_ok=True)


def get_active_source_state_path(user_id: str | None = None) -> Path:
    if user_id:
        safe_user = Path(user_id).name
        return resolve_backend_path(f"uploads/users/{safe_user}/active_source.json")
    return resolve_backend_path(ACTIVE_SOURCE_STATE_FILE)
