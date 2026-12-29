import logging
from typing import Any

from fastapi import HTTPException, status

from app.config.settings import settings
from app.services.active_source_service import get_active_source
from app.services.hybrid_search_service import fuse_results_rrf, rank_chunks_bm25
from app.services.vector_service import get_indexed_documents, query_vectors

logger = logging.getLogger(__name__)

VALID_SEARCH_MODES = {"hybrid", "vector", "bm25"}


def retrieve_relevant_chunks(
    question: str,
    limit: int | None = None,
    search_mode: str = "hybrid",
    upload_ids: list[str] | None = None,
) -> dict[str, Any]:
    cleaned_question = question.strip()
    if not cleaned_question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question cannot be empty.",
        )

    normalized_mode = (search_mode or "hybrid").lower()
    if normalized_mode not in VALID_SEARCH_MODES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="search_mode must be one of: hybrid, vector, bm25.",
        )

    final_limit = limit or settings.VECTOR_QUERY_LIMIT
    active_source = get_active_source()
    where_filter, resolved_upload_ids, scope_label = resolve_source_filter(upload_ids, active_source)

    corpus_docs = get_indexed_documents(where=where_filter)
    corpus_size = len(corpus_docs)
    candidate_limit = min(max(final_limit * 4, 20), corpus_size) if corpus_size else 0

    logger.debug(
        "Retrieval mode=%s scope=%s filter=%s corpus_size=%s",
        normalized_mode,
        scope_label,
        where_filter,
        corpus_size,
    )

    vector_matches: list[dict[str, Any]] = []
    bm25_matches: list[dict[str, Any]] = []

    if corpus_size > 0:
        if normalized_mode in {"hybrid", "vector"}:
            vector_results = query_vectors(
                cleaned_question,
                limit=candidate_limit if normalized_mode == "hybrid" else min(final_limit, corpus_size),
                where=where_filter,
            )
            vector_matches = vector_results["matches"]

        if normalized_mode in {"hybrid", "bm25"}:
            bm25_matches = rank_chunks_bm25(
                query=cleaned_question,
                documents=corpus_docs,
                limit=candidate_limit if normalized_mode == "hybrid" else final_limit,
            )

    if normalized_mode == "vector":
        chunks = [
            {
                **match,
                "bm25_score": None,
                "vector_rank": rank,
                "bm25_rank": None,
                "rrf_score": None,
                "matched_by": ["vector"],
            }
            for rank, match in enumerate(vector_matches, start=1)
        ]
    elif normalized_mode == "bm25":
        chunks = [
            {
                **match,
                "distance": None,
                "similarity_score": None,
                "vector_rank": None,
                "bm25_rank": rank,
                "rrf_score": None,
                "matched_by": ["bm25"],
            }
            for rank, match in enumerate(bm25_matches, start=1)
        ]
    else:
        chunks = fuse_results_rrf(
            vector_matches=vector_matches,
            bm25_matches=bm25_matches,
            limit=final_limit,
        )

    return {
        "status": "success",
        "question": cleaned_question,
        "collection": settings.CHROMA_COLLECTION_NAME,
        "embedding_model": settings.EMBEDDING_MODEL_NAME,
        "search_mode": normalized_mode,
        "scope": scope_label,
        "upload_ids": resolved_upload_ids,
        "corpus_chunks": corpus_size,
        "vector_candidates": len(vector_matches),
        "bm25_candidates": len(bm25_matches),
        "active_source": active_source,
        "metadata_filter": where_filter,
        "chunks": chunks,
    }


def resolve_source_filter(
    upload_ids: list[str] | None,
    active_source: dict[str, Any] | None,
) -> tuple[dict[str, Any] | None, list[str], str]:
    """Build ChromaDB filter for active source, multiple selected sources, or all indexed sources."""
    if upload_ids is None:
        if active_source and active_source.get("upload_id"):
            active_id = active_source["upload_id"]
            return {"upload_id": active_id}, [active_id], "active"
        return None, [], "all"

    cleaned_ids = [item.strip() for item in upload_ids if item and item.strip()]
    unique_ids = list(dict.fromkeys(cleaned_ids))

    if not unique_ids:
        return None, [], "all"

    if len(unique_ids) == 1:
        return {"upload_id": unique_ids[0]}, unique_ids, "single"

    return {"upload_id": {"$in": unique_ids}}, unique_ids, "multi"
