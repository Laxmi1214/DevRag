import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb
from fastapi import HTTPException, status
from sentence_transformers import SentenceTransformer

from app.config.settings import settings
from app.services.storage_service import get_chroma_db_dir, get_chunk_upload_dir
from app.services.supabase_store import (
    is_supabase_enabled,
    pg_reset_user_vectors,
    upsert_source_and_chunks,
)

logger = logging.getLogger(__name__)


def insert_chunk_embeddings(
    *,
    chunk_filename: str | None = None,
    reindex: bool = True,
    user_id: str | None = None,
) -> dict[str, Any]:
    chunk_files = resolve_chunk_files(chunk_filename, user_id=user_id)

    if is_supabase_enabled():
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required for Supabase vector indexing.",
            )
        inserted_count = 0
        indexed_files = []
        for chunk_file in chunk_files:
            payload = load_chunk_payload(chunk_file)
            if payload.get("user_id") != user_id:
                continue
            chunks = payload.get("chunks", [])
            if not chunks:
                continue
            embeddings = embed_texts([chunk["text"] for chunk in chunks])
            inserted_count += upsert_source_and_chunks(
                payload=payload,
                chunk_filename=chunk_file.name,
                embeddings=embeddings,
                user_id=user_id,
                reindex=reindex,
            )
            indexed_files.append(chunk_file.name)

        return {
            "status": "success",
            "message": "Chunk embeddings inserted into Supabase pgvector.",
            "backend": "supabase",
            "collection": "devrag_chunks",
            "embedding_model": settings.EMBEDDING_MODEL_NAME,
            "inserted_count": inserted_count,
            "indexed_files": indexed_files,
        }

    collection = get_collection()
    inserted_count = 0
    indexed_files = []

    for chunk_file in chunk_files:
        payload = load_chunk_payload(chunk_file)
        if user_id and payload.get("user_id") != user_id:
            continue
        chunks = payload.get("chunks", [])

        if not chunks:
            continue

        effective_user_id = user_id or payload.get("user_id")
        ids = [chunk["id"] for chunk in chunks]
        texts = [chunk["text"] for chunk in chunks]
        metadatas = [
            sanitize_metadata(
                {
                    **chunk.get("metadata", {}),
                    "chunk_index": chunk.get("chunk_index"),
                    "chunk_filename": chunk_file.name,
                    "source_type": payload.get("source_type"),
                    "source_id": payload.get("source_id"),
                    "source_name": payload.get("source_name"),
                    "upload_id": payload.get("upload_id"),
                    "user_id": effective_user_id,
                }
            )
            for chunk in chunks
        ]

        embeddings = embed_texts(texts)

        if reindex:
            existing = collection.get(ids=ids)
            existing_ids = existing.get("ids", [])
            if existing_ids:
                collection.delete(ids=existing_ids)

        collection.add(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        inserted_count += len(ids)
        indexed_files.append(chunk_file.name)

    return {
        "status": "success",
        "message": "Chunk embeddings inserted into ChromaDB.",
        "collection": settings.CHROMA_COLLECTION_NAME,
        "embedding_model": settings.EMBEDDING_MODEL_NAME,
        "inserted_count": inserted_count,
        "indexed_files": indexed_files,
    }


def list_available_chunk_files(user_id: str | None = None) -> dict[str, Any]:
    chunk_dir = get_chunk_upload_dir()
    files = []

    for path in sorted(chunk_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        payload = load_chunk_payload(path)
        if user_id and payload.get("user_id") != user_id:
            continue
        files.append(
            {
                "filename": path.name,
                "source_type": payload.get("source_type"),
                "source_id": payload.get("source_id"),
                "source_name": payload.get("source_name"),
                "upload_id": payload.get("upload_id"),
                "user_id": payload.get("user_id"),
                "chunk_count": payload.get("chunk_count", 0),
                "created_at": payload.get("created_at"),
                "metadata": payload.get("metadata", {}),
            }
        )

    return {
        "status": "success",
        "chunk_files": files,
    }


def reset_vector_collection(user_id: str | None = None) -> dict[str, Any]:
    if is_supabase_enabled() and user_id:
        return pg_reset_user_vectors(user_id)

    if user_id:
        collection = get_collection()
        existing = collection.get(where={"user_id": user_id})
        existing_ids = existing.get("ids", [])
        if existing_ids:
            collection.delete(ids=existing_ids)
        return {
            "status": "success",
            "message": "Your vectors were reset successfully.",
            "collection": settings.CHROMA_COLLECTION_NAME,
            "deleted_count": len(existing_ids),
        }

    client = get_chroma_client()

    try:
        client.delete_collection(settings.CHROMA_COLLECTION_NAME)
    except Exception:
        pass

    get_collection()

    return {
        "status": "success",
        "message": "Vector collection reset successfully.",
        "collection": settings.CHROMA_COLLECTION_NAME,
    }


def delete_vectors_by_upload_id(upload_id: str, user_id: str | None = None) -> int:
    collection = get_collection()
    where_filter: dict[str, Any] = (
        {"$and": [{"user_id": user_id}, {"upload_id": upload_id}]}
        if user_id
        else {"upload_id": upload_id}
    )
    existing = collection.get(where=where_filter)
    existing_ids = existing.get("ids", [])

    if existing_ids:
        collection.delete(ids=existing_ids)

    return len(existing_ids)


def get_indexed_documents(where: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    collection = get_collection()
    results = collection.get(where=where, include=["documents", "metadatas"])
    ids = results.get("ids") or []
    documents = results.get("documents") or []
    metadatas = results.get("metadatas") or []

    return [
        {
            "id": chunk_id,
            "text": documents[index] or "",
            "metadata": metadatas[index] or {},
        }
        for index, chunk_id in enumerate(ids)
    ]


def get_indexed_counts_by_upload_id(user_id: str | None = None) -> dict[str, int]:
    collection = get_collection()
    where_filter = {"user_id": user_id} if user_id else None
    results = collection.get(where=where_filter, include=["metadatas"])
    counts: dict[str, int] = {}

    for metadata in results.get("metadatas") or []:
        upload_id = (metadata or {}).get("upload_id")
        if upload_id:
            counts[upload_id] = counts.get(upload_id, 0) + 1

    return counts


def query_vectors(
    query: str,
    limit: int | None = None,
    where: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cleaned_query = query.strip()
    if not cleaned_query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query cannot be empty.",
        )

    query_limit = limit or settings.VECTOR_QUERY_LIMIT
    collection = get_collection()
    query_embedding = embed_texts([cleaned_query])[0]
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=query_limit,
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    matches = []
    ids = results.get("ids", [[]])[0]
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    for index, vector_id in enumerate(ids):
        matches.append(
            {
                "id": vector_id,
                "text": documents[index],
                "metadata": metadatas[index],
                "distance": distances[index],
                "similarity_score": distance_to_similarity_score(distances[index]),
                "source_name": metadatas[index].get("source_name"),
                "source_type": metadatas[index].get("source_type"),
            }
        )

    logger.debug(
        "Chroma query filter=%s retrieved_sources=%s",
        where,
        [match.get("source_name") for match in matches],
    )

    return {
        "status": "success",
        "query": cleaned_query,
        "collection": settings.CHROMA_COLLECTION_NAME,
        "embedding_model": settings.EMBEDDING_MODEL_NAME,
        "where": where,
        "matches": matches,
    }


def resolve_chunk_files(chunk_filename: str | None, user_id: str | None = None) -> list[Path]:
    chunk_dir = get_chunk_upload_dir()

    if chunk_filename:
        chunk_path = chunk_dir / Path(chunk_filename).name
        if not chunk_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chunk file was not found.",
            )
        if user_id:
            payload = load_chunk_payload(chunk_path)
            if payload.get("user_id") != user_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Chunk file was not found.",
                )
        return [chunk_path]

    chunk_files = sorted(path for path in chunk_dir.glob("*.json") if path.is_file())
    if user_id:
        chunk_files = [
            path for path in chunk_files if load_chunk_payload(path).get("user_id") == user_id
        ]
    if not chunk_files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No chunk files found to index.",
        )

    return chunk_files


def load_chunk_payload(chunk_file: Path) -> dict[str, Any]:
    try:
        return json.loads(chunk_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid chunk JSON file: {chunk_file.name}",
        ) from exc


def embed_texts(texts: list[str]) -> list[list[float]]:
    model = get_embedding_model()
    embeddings = model.encode(texts, normalize_embeddings=True)
    return embeddings.tolist()


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    return SentenceTransformer(settings.EMBEDDING_MODEL_NAME)


@lru_cache(maxsize=1)
def get_chroma_client():
    db_dir = get_chroma_db_dir()
    db_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(db_dir))


def get_collection():
    return get_chroma_client().get_or_create_collection(
        name=settings.CHROMA_COLLECTION_NAME,
        metadata={"embedding_model": settings.EMBEDDING_MODEL_NAME},
    )


def sanitize_metadata(metadata: dict[str, Any]) -> dict[str, str | int | float | bool]:
    sanitized = {}

    for key, value in metadata.items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            sanitized[key] = value
        else:
            sanitized[key] = json.dumps(value)

    return sanitized


def distance_to_similarity_score(distance: float) -> float:
    return round(1 / (1 + max(distance, 0)), 4)
