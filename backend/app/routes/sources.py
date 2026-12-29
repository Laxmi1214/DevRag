from fastapi import APIRouter

from app.services.source_service import activate_source, delete_source, list_sources
from app.utils.schemas import ActiveSourceRequest

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("")
async def get_sources() -> dict:
    return list_sources()


@router.post("/active")
async def set_source_active(payload: ActiveSourceRequest) -> dict:
    return activate_source(payload.upload_id)


@router.delete("/{upload_id}")
async def remove_source(upload_id: str) -> dict:
    return delete_source(upload_id)
