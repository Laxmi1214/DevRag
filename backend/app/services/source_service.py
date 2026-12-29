from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from app.services.active_source_service import (
    clear_active_source,
    get_active_source,
    set_active_source,
)
from app.services.storage_service import (
    get_chunk_upload_dir,
    get_image_upload_dir,
    get_pdf_upload_dir,
    get_url_upload_dir,
)
from app.services.vector_service import (
    delete_vectors_by_upload_id,
    get_indexed_counts_by_upload_id,
    list_available_chunk_files,
)


def list_sources() -> dict[str, Any]:
    active_source = get_active_source()
    active_upload_id = active_source.get("upload_id") if active_source else None
    chunk_files = list_available_chunk_files()["chunk_files"]
    indexed_counts = get_indexed_counts_by_upload_id()

    sources = []
    for item in chunk_files:
        upload_id = item.get("upload_id")
        if not upload_id:
            continue

        metadata = item.get("metadata") or {}
        indexed_chunks = indexed_counts.get(upload_id, 0)
        sources.append(
            {
                "upload_id": upload_id,
                "source_type": item.get("source_type"),
                "source_name": item.get("source_name") or metadata.get("filename") or metadata.get("url") or item["filename"],
                "filename": metadata.get("filename"),
                "stored_filename": metadata.get("stored_filename") or item.get("source_id"),
                "url": metadata.get("url"),
                "chunk_filename": item["filename"],
                "chunk_count": item.get("chunk_count", 0),
                "indexed_chunks": indexed_chunks,
                "is_indexed": indexed_chunks > 0,
                "created_at": item.get("created_at"),
                "is_active": upload_id == active_upload_id,
            }
        )

    return {
        "status": "success",
        "active_source": active_source,
        "total_sources": len(sources),
        "sources": sources,
    }


def activate_source(upload_id: str) -> dict[str, Any]:
    source = find_source_by_upload_id(upload_id)
    if not source:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge source not found.",
        )

    active_source = set_active_source(source)
    return {
        "status": "success",
        "message": "Active source updated.",
        "active_source": active_source,
    }


def delete_source(upload_id: str) -> dict[str, Any]:
    source = find_source_by_upload_id(upload_id)
    if not source:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge source not found.",
        )

    deleted_vectors = delete_vectors_by_upload_id(upload_id)

    chunk_filename = source.get("chunk_filename")
    if chunk_filename:
        chunk_path = get_chunk_upload_dir() / Path(chunk_filename).name
        chunk_path.unlink(missing_ok=True)

    delete_raw_source_file(source.get("source_type"), source.get("stored_filename"))

    active_source = get_active_source()
    next_active_source = active_source
    if active_source and active_source.get("upload_id") == upload_id:
        remaining = list_sources()["sources"]
        if remaining:
            next_active_source = set_active_source(remaining[0])
        else:
            clear_active_source()
            next_active_source = None

    return {
        "status": "success",
        "message": "Knowledge source deleted.",
        "deleted_upload_id": upload_id,
        "deleted_vectors": deleted_vectors,
        "active_source": next_active_source,
    }


def find_source_by_upload_id(upload_id: str) -> dict[str, Any] | None:
    cleaned_id = upload_id.strip()
    if not cleaned_id:
        return None

    for source in list_sources()["sources"]:
        if source["upload_id"] == cleaned_id:
            return source

    return None


def delete_raw_source_file(source_type: str | None, stored_filename: str | None) -> None:
    if not source_type or not stored_filename:
        return

    safe_name = Path(stored_filename).name
    if not safe_name:
        return

    directory_map = {
        "pdf": get_pdf_upload_dir,
        "image": get_image_upload_dir,
        "url": get_url_upload_dir,
    }
    dir_getter = directory_map.get(source_type)
    if not dir_getter:
        return

    (dir_getter() / safe_name).unlink(missing_ok=True)
