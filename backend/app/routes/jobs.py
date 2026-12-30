from fastapi import APIRouter, Depends, status

from app.config.settings import settings
from app.services.auth_service import require_user_id
from app.services.jobs_service import (
    create_job,
    delete_job,
    get_job,
    get_public_job,
    get_recruiter_dashboard,
    list_jobs,
    update_job,
)
from app.services.rate_limit_service import enforce_rate_limit
from app.services.rubric_service import extract_rubric_from_jd
from app.utils.schemas import JobCreateRequest, JobUpdateRequest, RubricPreviewRequest

router = APIRouter(prefix="/jobs", tags=["jobs"])
public_router = APIRouter(prefix="/public/jobs", tags=["public-jobs"])


@router.post("/rubric-preview")
async def preview_job_rubric(
    payload: RubricPreviewRequest,
    user_id: str = Depends(require_user_id),
) -> dict:
    enforce_rate_limit(
        scope="rubric",
        identifier=user_id,
        max_requests=settings.RAG_RATE_LIMIT_PER_MIN,
        window_seconds=60,
    )
    rubric = extract_rubric_from_jd(payload.title, payload.jd_text)
    return {"status": "success", "rubric": rubric}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_new_job(
    payload: JobCreateRequest,
    user_id: str = Depends(require_user_id),
) -> dict:
    if payload.rubric is None:
        enforce_rate_limit(
            scope="rubric",
            identifier=user_id,
            max_requests=settings.RAG_RATE_LIMIT_PER_MIN,
            window_seconds=60,
        )
    job = create_job(
        recruiter_id=user_id,
        title=payload.title,
        jd_text=payload.jd_text,
        company=payload.company,
        location=payload.location,
        rubric=payload.rubric.model_dump() if payload.rubric else None,
    )
    return {"status": "success", "job": job}


@router.get("")
async def get_recruiter_jobs(user_id: str = Depends(require_user_id)) -> dict:
    return list_jobs(user_id)


@router.get("/dashboard")
async def get_dashboard(user_id: str = Depends(require_user_id)) -> dict:
    return get_recruiter_dashboard(user_id)


@router.get("/{job_id}")
async def get_single_job(
    job_id: str,
    user_id: str = Depends(require_user_id),
) -> dict:
    return {"status": "success", "job": get_job(job_id, user_id)}


@router.patch("/{job_id}")
async def edit_job(
    job_id: str,
    payload: JobUpdateRequest,
    user_id: str = Depends(require_user_id),
) -> dict:
    updates = payload.model_dump(exclude_unset=True)
    if payload.rubric is not None:
        updates["rubric"] = payload.rubric.model_dump()
    return {"status": "success", "job": update_job(job_id, user_id, updates)}


@router.delete("/{job_id}")
async def remove_job(
    job_id: str,
    user_id: str = Depends(require_user_id),
) -> dict:
    return delete_job(job_id, user_id)


@public_router.get("/{job_id}")
async def read_public_job(job_id: str) -> dict:
    return get_public_job(job_id)
