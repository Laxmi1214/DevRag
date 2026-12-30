from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile, status

from app.config.settings import settings
from app.services.auth_service import require_user_id
from app.services.candidates_service import (
    apply_hr_override,
    delete_candidate,
    list_candidates_for_job,
)
from app.services.jobs_service import get_job, resolve_public_job_for_apply
from app.services.rate_limit_service import enforce_rate_limit
from app.services.screening_pipeline_service import (
    MAX_BULK_FILES,
    build_funnel_summary,
    queue_candidate_screening,
    read_and_validate_resume_file,
    run_screening_job_background,
)
from app.utils.schemas import CandidateReviewRequest

router = APIRouter(tags=["candidates"])
public_router = APIRouter(prefix="/public/jobs", tags=["public-apply"])


@router.get("/jobs/{job_id}/candidates")
async def get_job_candidates(
    job_id: str,
    user_id: str = Depends(require_user_id),
) -> dict:
    job = get_job(job_id, user_id)
    candidates = list_candidates_for_job(job_id, user_id)
    return {
        "status": "success",
        "job": job,
        "funnel": build_funnel_summary(candidates),
        "candidates": candidates,
    }


@router.post("/jobs/{job_id}/candidates/bulk", status_code=status.HTTP_202_ACCEPTED)
async def bulk_upload_resumes(
    job_id: str,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    user_id: str = Depends(require_user_id),
) -> dict:
    enforce_rate_limit(
        scope="bulk_upload",
        identifier=user_id,
        max_requests=settings.UPLOAD_RATE_LIMIT_PER_MIN,
        window_seconds=60,
    )
    job = get_job(job_id, user_id)

    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select at least one resume file.",
        )
    if len(files) > MAX_BULK_FILES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Upload up to {MAX_BULK_FILES} resumes at a time.",
        )

    queued: list[dict] = []
    skipped: list[dict] = []

    for upload_file in files:
        try:
            filename, content, file_kind = await read_and_validate_resume_file(upload_file)
        except HTTPException as exc:
            skipped.append({"filename": upload_file.filename or "file", "reason": exc.detail})
            continue

        candidate_name = Path(filename).stem.replace("_", " ").replace("-", " ").strip() or "Candidate"
        candidate = queue_candidate_screening(
            job=job,
            recruiter_id=user_id,
            candidate_name=candidate_name,
            email=None,
            filename=filename,
            source="bulk",
        )
        background_tasks.add_task(
            run_screening_job_background,
            candidate_id=candidate["candidate_id"],
            candidate_name=candidate["name"],
            job=job,
            recruiter_id=user_id,
            filename=filename,
            content=content,
            file_kind=file_kind,
        )
        queued.append(candidate)

    if not queued:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=skipped[0]["reason"] if skipped else "No valid resume files were uploaded.",
        )

    return {
        "status": "accepted",
        "message": f"Queued {len(queued)} resume(s) for AI screening.",
        "queued_count": len(queued),
        "queued": queued,
        "skipped": skipped,
    }


@router.patch("/candidates/{candidate_id}/review")
async def review_candidate(
    candidate_id: str,
    payload: CandidateReviewRequest,
    user_id: str = Depends(require_user_id),
) -> dict:
    updated = apply_hr_override(
        candidate_id=candidate_id,
        recruiter_id=user_id,
        decision=payload.decision,
        notes=payload.notes,
    )
    return {
        "status": "success",
        "candidate": updated,
    }


@router.delete("/candidates/{candidate_id}")
async def remove_candidate(
    candidate_id: str,
    user_id: str = Depends(require_user_id),
) -> dict:
    return delete_candidate(candidate_id, user_id)


@public_router.post("/{job_id}/apply", status_code=status.HTTP_202_ACCEPTED)
async def apply_to_job_public(
    job_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    name: str = Form(...),
    email: str = Form(...),
    file: UploadFile = File(...),
) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        scope="public_apply",
        identifier=client_ip,
        max_requests=10,
        window_seconds=60,
    )

    cleaned_name = name.strip()
    cleaned_email = email.strip()
    if len(cleaned_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter your full name.",
        )
    if "@" not in cleaned_email or "." not in cleaned_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid email address.",
        )

    job, recruiter_id = resolve_public_job_for_apply(job_id)
    filename, content, file_kind = await read_and_validate_resume_file(file)

    candidate = queue_candidate_screening(
        job=job,
        recruiter_id=recruiter_id,
        candidate_name=cleaned_name,
        email=cleaned_email,
        filename=filename,
        source="apply_link",
    )
    background_tasks.add_task(
        run_screening_job_background,
        candidate_id=candidate["candidate_id"],
        candidate_name=cleaned_name,
        job=job,
        recruiter_id=recruiter_id,
        filename=filename,
        content=content,
        file_kind=file_kind,
    )

    return {
        "status": "accepted",
        "message": "Application received! Thank you for applying.",
        "application_id": candidate["candidate_id"],
        "job_title": job["title"],
    }
