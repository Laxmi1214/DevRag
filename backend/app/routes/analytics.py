from fastapi import APIRouter

from app.services.analytics_service import clear_query_history, get_overview_analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
async def get_overview() -> dict:
    return get_overview_analytics()


@router.delete("/history")
async def reset_history() -> dict:
    return clear_query_history()
