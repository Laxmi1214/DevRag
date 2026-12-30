import logging
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import fitz
from fastapi import HTTPException, UploadFile, status

from app.agent.screening_graph import run_candidate_screening
from app.config.settings import settings
from app.services.candidates_service import create_candidate_record, update_candidate_record
from app.services.ocr_service import extract_image_text

logger = logging.getLogger(__name__)

ALLOWED_PDF_EXT = {".pdf"}
ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg"}
MAX_BULK_FILES = 20

# Process 1 resume at a time to stay safely within Groq free-tier TPM limits on bulk uploads.
_SCREENING_SEMAPHORE = threading.Semaphore(1)


async def read_and_validate_resume_file(file: UploadFile) -> tuple[str, bytes, str]:
    filename = Path(file.filename or "resume.pdf").name
    ext = Path(filename).suffix.lower()

    if ext not in ALLOWED_PDF_EXT and ext not in ALLOWED_IMAGE_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type for '{filename}'. Upload PDF, PNG, or JPG.",
        )

    content = await file.read()
    await file.close()

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file '{filename}' is empty.",
        )

    if ext in ALLOWED_PDF_EXT:
        max_bytes = max(1, int(settings.MAX_PDF_UPLOAD_MB)) * 1024 * 1024
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"PDF '{filename}' exceeds {settings.MAX_PDF_UPLOAD_MB} MB limit.",
            )
        return filename, content, "pdf"

    max_bytes = max(1, int(settings.MAX_IMAGE_UPLOAD_MB)) * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image '{filename}' exceeds {settings.MAX_IMAGE_UPLOAD_MB} MB limit.",
        )
    return filename, content, "image"


def extract_resume_text_from_bytes(content: bytes, filename: str, file_kind: str) -> str:
    if file_kind == "pdf":
        try:
            with fitz.open(stream=content, filetype="pdf") as doc:
                text = "\n\n".join(page.get_text("text").strip() for page in doc).strip()
        except Exception as exc:
            raise ValueError(f"Could not read PDF '{filename}'.") from exc

        if not text:
            raise ValueError(f"No extractable text found in PDF '{filename}'.")
        return text

    suffix = Path(filename).suffix.lower() or ".png"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        return extract_image_text(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def queue_candidate_screening(
    *,
    job: dict[str, Any],
    recruiter_id: str,
    candidate_name: str,
    email: str | None,
    filename: str,
    source: str,
) -> dict[str, Any]:
    return create_candidate_record(
        job_id=job["job_id"],
        recruiter_id=recruiter_id,
        name=candidate_name,
        email=email,
        source=source,
        filename=filename,
    )


def run_screening_job_background(
    *,
    candidate_id: str,
    candidate_name: str,
    job: dict[str, Any],
    recruiter_id: str,
    filename: str,
    content: bytes,
    file_kind: str,
) -> None:
    """Execute the 5-node LangGraph screening workflow in a background thread."""
    with _SCREENING_SEMAPHORE:
        try:
            update_candidate_record(
                candidate_id,
                recruiter_id,
                {"status": "screening", "error_message": None},
            )

            raw_text = extract_resume_text_from_bytes(content, filename, file_kind)
            result = run_candidate_screening(
                {
                    "candidate_id": candidate_id,
                    "candidate_name": candidate_name,
                    "job_id": job["job_id"],
                    "job_title": job["title"],
                    "recruiter_id": recruiter_id,
                    "filename": filename,
                    "raw_text": raw_text,
                    "rubric": job.get("rubric") or {},
                }
            )

            update_candidate_record(
                candidate_id,
                recruiter_id,
                {
                    "status": "screened",
                    "upload_id": result.get("upload_id"),
                    "routing_decision": result.get("routing_decision"),
                    "overall_score": result.get("overall_score"),
                    "confidence": result.get("confidence"),
                    "scorecard": result.get("scorecard") or [],
                    "evidence": result.get("evidence") or [],
                    "missing_skills": result.get("missing_skills") or [],
                    "interview_questions": result.get("interview_questions") or [],
                    "review_reason": result.get("review_reason"),
                    "gap_summary": result.get("gap_summary"),
                    "screened_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": None,
                },
            )
        except Exception as exc:
            logger.exception("Screening failed for candidate=%s", candidate_id)
            update_candidate_record(
                candidate_id,
                recruiter_id,
                {
                    "status": "failed",
                    "error_message": str(exc)[:300] or "Screening failed.",
                },
            )


def build_funnel_summary(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(candidates)
    queued = 0
    screened = 0
    failed = 0
    shortlisted = 0
    human_review = 0
    rejected = 0
    scores: list[float] = []

    for cand in candidates:
        status_val = cand.get("status")
        if status_val in {"queued", "screening"}:
            queued += 1
        elif status_val == "failed":
            failed += 1
        else:
            screened += 1

        if isinstance(cand.get("overall_score"), (int, float)):
            scores.append(float(cand["overall_score"]))

        effective = cand.get("hr_decision") or cand.get("routing_decision")
        if effective == "shortlist":
            shortlisted += 1
        elif effective == "human_review":
            human_review += 1
        elif effective == "reject":
            rejected += 1

    return {
        "total": total,
        "queued": queued,
        "screened": screened,
        "failed": failed,
        "shortlisted": shortlisted,
        "human_review": human_review,
        "rejected": rejected,
        "avg_score": round(sum(scores) / len(scores), 1) if scores else None,
    }
