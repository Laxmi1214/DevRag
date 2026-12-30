import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status

from app.services.rubric_service import extract_rubric_from_jd, normalize_rubric
from app.services.storage_service import resolve_backend_path
from app.services.supabase_store import get_pg_connection, is_supabase_enabled

PUBLIC_JOBS_INDEX_FILE = "uploads/public_jobs_index.json"


def create_job(
    *,
    recruiter_id: str,
    title: str,
    jd_text: str,
    company: str | None = None,
    location: str | None = None,
    rubric: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cleaned_title = (title or "").strip()
    cleaned_jd = (jd_text or "").strip()

    if len(cleaned_title) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job title must be at least 2 characters.",
        )
    if len(cleaned_jd) < 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Paste a longer job description (at least 30 characters).",
        )

    final_rubric = (
        normalize_rubric(rubric, fallback_title=cleaned_title)
        if rubric
        else extract_rubric_from_jd(cleaned_title, cleaned_jd)
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    job_id = uuid4().hex[:12]

    job = {
        "job_id": job_id,
        "recruiter_id": recruiter_id,
        "title": cleaned_title,
        "company": (company or "").strip() or None,
        "location": (location or "").strip() or None,
        "jd_text": cleaned_jd,
        "rubric": final_rubric,
        "status": "open",
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO recruitment_jobs (
                        job_id, recruiter_id, title, company, location, jd_text, rubric, status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, 'open')
                    RETURNING job_id, recruiter_id, title, company, location, jd_text,
                              rubric, status, created_at, updated_at
                    """,
                    (
                        job_id,
                        recruiter_id,
                        cleaned_title,
                        job["company"],
                        job["location"],
                        cleaned_jd,
                        json.dumps(final_rubric),
                    ),
                )
                row = cur.fetchone()
            conn.commit()
        return _format_pg_job(row)

    jobs = _load_local_jobs(recruiter_id)
    jobs.insert(0, job)
    _save_local_jobs(recruiter_id, jobs)
    _update_public_index(job_id, recruiter_id)
    return _public_recruiter_job(job)


def list_jobs(recruiter_id: str) -> dict[str, Any]:
    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        j.job_id, j.recruiter_id, j.title, j.company, j.location,
                        j.jd_text, j.rubric, j.status, j.created_at, j.updated_at,
                        COUNT(c.candidate_id)::int AS candidate_count,
                        COUNT(c.candidate_id) FILTER (WHERE c.routing_decision = 'shortlist')::int AS shortlisted_count,
                        COUNT(c.candidate_id) FILTER (WHERE c.routing_decision = 'human_review')::int AS review_count,
                        COUNT(c.candidate_id) FILTER (WHERE c.routing_decision = 'reject')::int AS rejected_count
                    FROM recruitment_jobs j
                    LEFT JOIN recruitment_candidates c
                        ON c.job_id = j.job_id AND c.recruiter_id = j.recruiter_id
                    WHERE j.recruiter_id = %s
                    GROUP BY j.job_id
                    ORDER BY j.created_at DESC
                    """,
                    (recruiter_id,),
                )
                rows = cur.fetchall()
        jobs = [_format_pg_job(row) for row in rows]
    else:
        from app.services.candidates_service import list_candidates_for_job

        jobs = []
        for item in _load_local_jobs(recruiter_id):
            cands = list_candidates_for_job(item["job_id"], recruiter_id)
            counts = _count_candidate_buckets(cands)
            jobs.append(_public_recruiter_job({**item, **counts}))

    return {
        "status": "success",
        "backend": "supabase" if is_supabase_enabled() else "local",
        "total_jobs": len(jobs),
        "jobs": jobs,
    }


def get_job(job_id: str, recruiter_id: str) -> dict[str, Any]:
    cleaned_id = (job_id or "").strip()
    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT job_id, recruiter_id, title, company, location, jd_text,
                           rubric, status, created_at, updated_at
                    FROM recruitment_jobs
                    WHERE job_id = %s AND recruiter_id = %s
                    """,
                    (cleaned_id, recruiter_id),
                )
                row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        return _format_pg_job(row)

    for job in _load_local_jobs(recruiter_id):
        if job["job_id"] == cleaned_id:
            return _public_recruiter_job(job)

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")


def update_job(
    job_id: str,
    recruiter_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    existing = get_job(job_id, recruiter_id)

    next_title = (updates.get("title") or existing["title"]).strip()
    next_company = updates["company"].strip() or None if "company" in updates and updates["company"] is not None else existing.get("company")
    next_location = updates["location"].strip() or None if "location" in updates and updates["location"] is not None else existing.get("location")
    next_jd = (updates.get("jd_text") or existing["jd_text"]).strip()
    next_status = updates.get("status") or existing["status"]
    next_rubric = (
        normalize_rubric(updates["rubric"], fallback_title=next_title)
        if updates.get("rubric") is not None
        else existing["rubric"]
    )

    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE recruitment_jobs
                    SET title = %s,
                        company = %s,
                        location = %s,
                        jd_text = %s,
                        status = %s,
                        rubric = %s::jsonb,
                        updated_at = NOW()
                    WHERE job_id = %s AND recruiter_id = %s
                    RETURNING job_id, recruiter_id, title, company, location, jd_text,
                              rubric, status, created_at, updated_at
                    """,
                    (
                        next_title,
                        next_company,
                        next_location,
                        next_jd,
                        next_status,
                        json.dumps(next_rubric),
                        job_id,
                        recruiter_id,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
        return _format_pg_job(row)

    jobs = _load_local_jobs(recruiter_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    updated_job = None
    for index, job in enumerate(jobs):
        if job["job_id"] == job_id:
            updated_job = {
                **job,
                "title": next_title,
                "company": next_company,
                "location": next_location,
                "jd_text": next_jd,
                "status": next_status,
                "rubric": next_rubric,
                "updated_at": now_iso,
            }
            jobs[index] = updated_job
            break

    _save_local_jobs(recruiter_id, jobs)
    return _public_recruiter_job(updated_job)


def delete_job(job_id: str, recruiter_id: str) -> dict[str, Any]:
    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM recruitment_jobs WHERE job_id = %s AND recruiter_id = %s RETURNING job_id",
                    (job_id, recruiter_id),
                )
                deleted = cur.fetchone()
            conn.commit()
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        return {"status": "success", "deleted_job_id": job_id}

    jobs = _load_local_jobs(recruiter_id)
    remaining = [job for job in jobs if job["job_id"] != job_id]
    if len(remaining) == len(jobs):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    _save_local_jobs(recruiter_id, remaining)
    _remove_public_index(job_id)
    return {"status": "success", "deleted_job_id": job_id}


def get_public_job(job_id: str) -> dict[str, Any]:
    """Return ONLY safe public fields for candidates opening /apply/:jobId."""
    cleaned_id = (job_id or "").strip()
    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT job_id, title, company, location, jd_text, rubric, status, created_at
                    FROM recruitment_jobs
                    WHERE job_id = %s
                    """,
                    (cleaned_id,),
                )
                row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        rubric = row["rubric"] or {}
        return {
            "status": "success",
            "job": {
                "job_id": row["job_id"],
                "title": row["title"],
                "company": row["company"],
                "location": row["location"],
                "jd_text": row["jd_text"],
                "job_status": row["status"],
                "must_have_skills": rubric.get("must_have_skills") or [],
                "min_years_experience": rubric.get("min_years_experience") or 0,
                "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            },
        }

    index = _load_public_index()
    recruiter_id = index.get(cleaned_id)
    if not recruiter_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    job = get_job(cleaned_id, recruiter_id)
    rubric = job.get("rubric") or {}
    return {
        "status": "success",
        "job": {
            "job_id": job["job_id"],
            "title": job["title"],
            "company": job.get("company"),
            "location": job.get("location"),
            "jd_text": job["jd_text"],
            "job_status": job["status"],
            "must_have_skills": rubric.get("must_have_skills") or [],
            "min_years_experience": rubric.get("min_years_experience") or 0,
            "created_at": job.get("created_at"),
        },
    }


def resolve_public_job_for_apply(job_id: str) -> tuple[dict[str, Any], str]:
    """Look up an open job and its owning recruiter_id for public candidate submission."""
    cleaned_id = (job_id or "").strip()
    if is_supabase_enabled():
        with get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT job_id, recruiter_id, title, company, location, jd_text,
                           rubric, status, created_at, updated_at
                    FROM recruitment_jobs
                    WHERE job_id = %s
                    """,
                    (cleaned_id,),
                )
                row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        if row["status"] != "open":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This position is no longer accepting applications.",
            )
        return _format_pg_job(row), row["recruiter_id"]

    index = _load_public_index()
    recruiter_id = index.get(cleaned_id)
    if not recruiter_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    job = get_job(cleaned_id, recruiter_id)
    if job["status"] != "open":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This position is no longer accepting applications.",
        )
    return job, recruiter_id


def get_recruiter_dashboard(recruiter_id: str) -> dict[str, Any]:
    from app.services.candidates_service import list_candidates_for_job

    jobs_list = list_jobs(recruiter_id)["jobs"]
    open_jobs = sum(1 for job in jobs_list if job.get("status") == "open")

    all_candidates: list[dict[str, Any]] = []
    job_title_map = {job["job_id"]: job["title"] for job in jobs_list}
    for job in jobs_list:
        for cand in list_candidates_for_job(job["job_id"], recruiter_id):
            all_candidates.append(
                {
                    **cand,
                    "job_title": job_title_map.get(cand.get("job_id"), "Role"),
                }
            )

    all_candidates.sort(key=lambda item: item.get("created_at") or "", reverse=True)

    shortlisted = 0
    human_review = 0
    rejected = 0
    queued = 0
    apply_link_count = 0
    bulk_count = 0
    scores: list[float] = []

    for cand in all_candidates:
        if cand.get("source") == "apply_link":
            apply_link_count += 1
        else:
            bulk_count += 1

        if cand.get("status") in {"queued", "screening"}:
            queued += 1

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
        "status": "success",
        "summary": {
            "total_jobs": len(jobs_list),
            "open_jobs": open_jobs,
            "total_candidates": len(all_candidates),
            "queued": queued,
            "shortlisted": shortlisted,
            "human_review": human_review,
            "rejected": rejected,
            "avg_score": round(sum(scores) / len(scores), 1) if scores else None,
            "by_source": {
                "apply_link": apply_link_count,
                "bulk": bulk_count,
            },
        },
        "jobs": jobs_list[:6],
        "recent_candidates": all_candidates[:8],
    }


def _count_candidate_buckets(candidates: list[dict[str, Any]]) -> dict[str, int]:
    shortlisted = 0
    review = 0
    rejected = 0
    for cand in candidates:
        decision = cand.get("hr_decision") or cand.get("routing_decision")
        if decision == "shortlist":
            shortlisted += 1
        elif decision == "human_review":
            review += 1
        elif decision == "reject":
            rejected += 1
    return {
        "candidate_count": len(candidates),
        "shortlisted_count": shortlisted,
        "review_count": review,
        "rejected_count": rejected,
    }


def _format_pg_job(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "job_id": row["job_id"],
        "title": row["title"],
        "company": row.get("company"),
        "location": row.get("location"),
        "jd_text": row["jd_text"],
        "rubric": row.get("rubric") or {},
        "status": row["status"],
        "candidate_count": int(row.get("candidate_count") or 0),
        "shortlisted_count": int(row.get("shortlisted_count") or 0),
        "review_count": int(row.get("review_count") or 0),
        "rejected_count": int(row.get("rejected_count") or 0),
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
    }


def _public_recruiter_job(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "job_id": job["job_id"],
        "title": job["title"],
        "company": job.get("company"),
        "location": job.get("location"),
        "jd_text": job["jd_text"],
        "rubric": job.get("rubric") or {},
        "status": job.get("status", "open"),
        "candidate_count": int(job.get("candidate_count") or 0),
        "shortlisted_count": int(job.get("shortlisted_count") or 0),
        "review_count": int(job.get("review_count") or 0),
        "rejected_count": int(job.get("rejected_count") or 0),
        "created_at": job.get("created_at"),
        "updated_at": job.get("updated_at"),
    }


def _get_jobs_path(recruiter_id: str) -> Path:
    safe_id = Path(recruiter_id).name
    return resolve_backend_path(f"uploads/users/{safe_id}/jobs.json")


def _load_local_jobs(recruiter_id: str) -> list[dict[str, Any]]:
    path = _get_jobs_path(recruiter_id)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save_local_jobs(recruiter_id: str, jobs: list[dict[str, Any]]) -> None:
    path = _get_jobs_path(recruiter_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jobs, indent=2), encoding="utf-8")


def _load_public_index() -> dict[str, str]:
    path = resolve_backend_path(PUBLIC_JOBS_INDEX_FILE)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _update_public_index(job_id: str, recruiter_id: str) -> None:
    index = _load_public_index()
    index[job_id] = recruiter_id
    path = resolve_backend_path(PUBLIC_JOBS_INDEX_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(index, indent=2), encoding="utf-8")


def _remove_public_index(job_id: str) -> None:
    index = _load_public_index()
    if job_id in index:
        del index[job_id]
        path = resolve_backend_path(PUBLIC_JOBS_INDEX_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(index, indent=2), encoding="utf-8")
