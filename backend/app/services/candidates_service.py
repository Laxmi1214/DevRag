import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status

from app.services.storage_service import resolve_backend_path
from app.services.supabase_store import get_pg_connection, is_supabase_enabled
from app.services.vector_service import delete_vectors_by_upload_id


def create_candidate_record(
    *,
    job_id: str,
    recruiter_id: str,
    name: str,
    email: str | None = None,
    source: str = "bulk",
    filename: str | None = None,
) -> dict[str, Any]:
    candidate_id = uuid4().hex[:12]
    now_iso = datetime.now(timezone.utc).isoformat()
    cleaned_name = (name or "").strip() or (Path(filename).stem if filename else "Candidate")
    cleaned_email = (email or "").strip() or None

    record: dict[str, Any] = {
        "candidate_id": candidate_id,
        "job_id": job_id,
        "recruiter_id": recruiter_id,
        "name": cleaned_name,
        "email": cleaned_email,
        "source": source,
        "filename": filename,
        "upload_id": None,
        "status": "queued",
        "routing_decision": None,
        "overall_score": None,
        "confidence": None,
        "scorecard": [],
        "evidence": [],
        "missing_skills": [],
        "interview_questions": [],
        "review_reason": None,
        "gap_summary": None,
        "hr_decision": None,
        "hr_notes": None,
        "error_message": None,
        "created_at": now_iso,
        "screened_at": None,
    }

    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO recruitment_candidates (
                        candidate_id, job_id, recruiter_id, name, email, source, filename, status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'queued')
                    RETURNING *
                    """,
                    (candidate_id, job_id, recruiter_id, cleaned_name, cleaned_email, source, filename),
                )
                row = cur.fetchone()
            conn.commit()
        return _format_pg_candidate(row)

    records = _load_local_candidates(recruiter_id)
    records.insert(0, record)
    _save_local_candidates(recruiter_id, records)
    return _public_candidate(record)


def update_candidate_record(
    candidate_id: str,
    recruiter_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    if is_supabase_enabled():
        allowed_json = {"scorecard", "evidence", "missing_skills", "interview_questions"}
        allowed_scalar = {
            "upload_id", "status", "routing_decision", "overall_score", "confidence",
            "review_reason", "gap_summary", "hr_decision", "hr_notes", "error_message",
            "screened_at",
        }
        set_parts: list[str] = []
        params: list[Any] = []
        for key, value in updates.items():
            if key in allowed_json:
                set_parts.append(f"{key} = %s::jsonb")
                params.append(json.dumps(value if value is not None else []))
            elif key in allowed_scalar:
                set_parts.append(f"{key} = %s")
                params.append(value)

        if not set_parts:
            return get_candidate(candidate_id, recruiter_id)

        params.extend([candidate_id, recruiter_id])
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE recruitment_candidates
                    SET {', '.join(set_parts)}
                    WHERE candidate_id = %s AND recruiter_id = %s
                    RETURNING *
                    """,
                    tuple(params),
                )
                row = cur.fetchone()
            conn.commit()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found.")
        return _format_pg_candidate(row)

    records = _load_local_candidates(recruiter_id)
    updated = None
    for index, record in enumerate(records):
        if record["candidate_id"] == candidate_id:
            updated = {**record, **updates}
            records[index] = updated
            break

    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found.")

    _save_local_candidates(recruiter_id, records)
    return _public_candidate(updated)


def list_candidates_for_job(job_id: str, recruiter_id: str) -> list[dict[str, Any]]:
    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT * FROM recruitment_candidates
                    WHERE job_id = %s AND recruiter_id = %s
                    ORDER BY overall_score DESC NULLS LAST, created_at DESC
                    """,
                    (job_id, recruiter_id),
                )
                rows = cur.fetchall()
        return [_format_pg_candidate(row) for row in rows]

    items = [
        _public_candidate(record)
        for record in _load_local_candidates(recruiter_id)
        if record.get("job_id") == job_id
    ]
    items.sort(
        key=lambda item: (
            item["overall_score"] is not None,
            item["overall_score"] if item["overall_score"] is not None else -1.0,
        ),
        reverse=True,
    )
    return items


def get_candidate(candidate_id: str, recruiter_id: str) -> dict[str, Any]:
    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM recruitment_candidates WHERE candidate_id = %s AND recruiter_id = %s",
                    (candidate_id, recruiter_id),
                )
                row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found.")
        return _format_pg_candidate(row)

    for record in _load_local_candidates(recruiter_id):
        if record["candidate_id"] == candidate_id:
            return _public_candidate(record)

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found.")


def apply_hr_override(
    candidate_id: str,
    recruiter_id: str,
    decision: str,
    notes: str | None = None,
) -> dict[str, Any]:
    if decision not in {"shortlist", "human_review", "reject"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Decision must be shortlist, human_review, or reject.",
        )

    return update_candidate_record(
        candidate_id,
        recruiter_id,
        {
            "hr_decision": decision,
            "hr_notes": (notes or "").strip() or None,
        },
    )


def delete_candidate(candidate_id: str, recruiter_id: str) -> dict[str, Any]:
    candidate = get_candidate(candidate_id, recruiter_id)
    upload_id = candidate.get("upload_id")

    if upload_id:
        try:
            delete_vectors_by_upload_id(upload_id, user_id=recruiter_id)
        except Exception:
            pass

    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM recruitment_candidates WHERE candidate_id = %s AND recruiter_id = %s",
                    (candidate_id, recruiter_id),
                )
            conn.commit()
    else:
        records = [
            record
            for record in _load_local_candidates(recruiter_id)
            if record["candidate_id"] != candidate_id
        ]
        _save_local_candidates(recruiter_id, records)

    return {"status": "success", "deleted_candidate_id": candidate_id}


def _format_pg_candidate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "candidate_id": row["candidate_id"],
        "job_id": row["job_id"],
        "name": row["name"],
        "email": row.get("email"),
        "source": row.get("source"),
        "filename": row.get("filename"),
        "upload_id": row.get("upload_id"),
        "status": row["status"],
        "routing_decision": row.get("routing_decision"),
        "overall_score": row.get("overall_score"),
        "confidence": row.get("confidence"),
        "scorecard": row.get("scorecard") or [],
        "evidence": row.get("evidence") or [],
        "missing_skills": row.get("missing_skills") or [],
        "interview_questions": row.get("interview_questions") or [],
        "review_reason": row.get("review_reason"),
        "gap_summary": row.get("gap_summary"),
        "hr_decision": row.get("hr_decision"),
        "hr_notes": row.get("hr_notes"),
        "effective_decision": row.get("hr_decision") or row.get("routing_decision"),
        "error_message": row.get("error_message"),
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        "screened_at": row["screened_at"].isoformat() if row.get("screened_at") else None,
    }


def _public_candidate(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "candidate_id": record["candidate_id"],
        "job_id": record["job_id"],
        "name": record["name"],
        "email": record.get("email"),
        "source": record.get("source"),
        "filename": record.get("filename"),
        "upload_id": record.get("upload_id"),
        "status": record["status"],
        "routing_decision": record.get("routing_decision"),
        "overall_score": record.get("overall_score"),
        "confidence": record.get("confidence"),
        "scorecard": record.get("scorecard") or [],
        "evidence": record.get("evidence") or [],
        "missing_skills": record.get("missing_skills") or [],
        "interview_questions": record.get("interview_questions") or [],
        "review_reason": record.get("review_reason"),
        "gap_summary": record.get("gap_summary"),
        "hr_decision": record.get("hr_decision"),
        "hr_notes": record.get("hr_notes"),
        "effective_decision": record.get("hr_decision") or record.get("routing_decision"),
        "error_message": record.get("error_message"),
        "created_at": record.get("created_at"),
        "screened_at": record.get("screened_at"),
    }


def _get_candidates_path(recruiter_id: str) -> Path:
    safe_id = Path(recruiter_id).name
    return resolve_backend_path(f"uploads/users/{safe_id}/candidates.json")


def _load_local_candidates(recruiter_id: str) -> list[dict[str, Any]]:
    path = _get_candidates_path(recruiter_id)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save_local_candidates(recruiter_id: str, records: list[dict[str, Any]]) -> None:
    path = _get_candidates_path(recruiter_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, indent=2), encoding="utf-8")
