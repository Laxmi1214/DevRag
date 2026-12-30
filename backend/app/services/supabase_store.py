import json
from typing import Any

from fastapi import HTTPException, status

from app.config.settings import settings


def is_supabase_enabled() -> bool:
    return (settings.VECTOR_BACKEND or "chroma").strip().lower() == "supabase"


def get_supabase_db_url() -> str:
    db_url = (settings.SUPABASE_DB_URL or "").strip()
    if not db_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SUPABASE_DB_URL is required when VECTOR_BACKEND=supabase.",
        )
    return db_url


def get_pg_connection():
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="psycopg is not installed. Run pip install -r requirements.txt.",
        ) from exc

    try:
        return psycopg.connect(
            get_supabase_db_url(),
            row_factory=dict_row,
            prepare_threshold=None,
            connect_timeout=10,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not connect to Supabase Postgres database. Check SUPABASE_DB_URL.",
        ) from exc


def format_pgvector(values: list[float]) -> str:
    return "[" + ",".join(f"{float(v):.8f}" for v in values) + "]"


def upsert_source_and_chunks(
    *,
    payload: dict[str, Any],
    chunk_filename: str,
    embeddings: list[list[float]],
    user_id: str,
    reindex: bool = True,
) -> int:
    upload_id = payload.get("upload_id")
    source_type = payload.get("source_type")
    source_name = payload.get("source_name") or chunk_filename
    metadata = payload.get("metadata") or {}
    chunks = payload.get("chunks") or []

    if not upload_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Chunk payload is missing upload_id.",
        )

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO devrag_sources (
                    upload_id, user_id, source_type, source_name, filename,
                    stored_filename, url, chunk_filename, chunk_count, metadata
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (upload_id) DO UPDATE SET
                    source_name = EXCLUDED.source_name,
                    chunk_filename = EXCLUDED.chunk_filename,
                    chunk_count = EXCLUDED.chunk_count,
                    metadata = EXCLUDED.metadata
                WHERE devrag_sources.user_id = EXCLUDED.user_id
                """,
                (
                    upload_id,
                    user_id,
                    source_type,
                    source_name,
                    metadata.get("filename"),
                    metadata.get("stored_filename") or payload.get("source_id"),
                    metadata.get("url"),
                    chunk_filename,
                    len(chunks),
                    json.dumps(metadata),
                ),
            )

            if reindex:
                cur.execute(
                    "DELETE FROM devrag_chunks WHERE user_id = %s AND upload_id = %s",
                    (user_id, upload_id),
                )

            for chunk, embedding in zip(chunks, embeddings):
                chunk_meta = {
                    **(chunk.get("metadata") or {}),
                    "chunk_index": chunk.get("chunk_index"),
                    "chunk_filename": chunk_filename,
                    "source_type": source_type,
                    "source_id": payload.get("source_id"),
                    "source_name": source_name,
                    "upload_id": upload_id,
                    "user_id": user_id,
                }
                cur.execute(
                    """
                    INSERT INTO devrag_chunks (
                        id, upload_id, user_id, chunk_index, text, metadata, embedding
                    )
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::vector)
                    ON CONFLICT (id) DO UPDATE SET
                        text = EXCLUDED.text,
                        metadata = EXCLUDED.metadata,
                        embedding = EXCLUDED.embedding
                    WHERE devrag_chunks.user_id = EXCLUDED.user_id
                    """,
                    (
                        chunk["id"],
                        upload_id,
                        user_id,
                        int(chunk.get("chunk_index") or 0),
                        chunk.get("text") or "",
                        json.dumps(chunk_meta),
                        format_pgvector(embedding),
                    ),
                )
        conn.commit()

    return len(chunks)


def pg_list_sources(user_id: str) -> dict[str, Any]:
    active_source = pg_get_active_source(user_id)
    active_upload_id = active_source.get("upload_id") if active_source else None

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    s.upload_id,
                    s.source_type,
                    s.source_name,
                    s.filename,
                    s.stored_filename,
                    s.url,
                    s.chunk_filename,
                    s.chunk_count,
                    s.created_at,
                    COUNT(c.id)::int AS indexed_chunks
                FROM devrag_sources s
                LEFT JOIN devrag_chunks c
                    ON c.upload_id = s.upload_id AND c.user_id = s.user_id
                WHERE s.user_id = %s
                GROUP BY s.upload_id
                ORDER BY s.created_at DESC
                """,
                (user_id,),
            )
            rows = cur.fetchall()

    sources = [
        {
            "upload_id": row["upload_id"],
            "source_type": row["source_type"],
            "source_name": row["source_name"],
            "filename": row["filename"],
            "stored_filename": row["stored_filename"],
            "url": row["url"],
            "chunk_filename": row["chunk_filename"],
            "chunk_count": row["chunk_count"],
            "indexed_chunks": row["indexed_chunks"],
            "is_indexed": row["indexed_chunks"] > 0,
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            "is_active": row["upload_id"] == active_upload_id,
        }
        for row in rows
    ]

    return {
        "status": "success",
        "backend": "supabase",
        "active_source": active_source,
        "total_sources": len(sources),
        "sources": sources,
    }


def pg_get_active_source(user_id: str) -> dict[str, Any] | None:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT upload_id, source_type, source_name, filename, url,
                       chunk_filename, user_id, activated_at
                FROM devrag_active_sources
                WHERE user_id = %s
                """,
                (user_id,),
            )
            row = cur.fetchone()

    if not row:
        return None

    return {
        "upload_id": row["upload_id"],
        "source_type": row["source_type"],
        "source_name": row["source_name"],
        "filename": row["filename"],
        "url": row["url"],
        "chunk_filename": row["chunk_filename"],
        "user_id": row["user_id"],
        "activated_at": row["activated_at"].isoformat() if row["activated_at"] else None,
    }


def pg_set_active_source(source: dict[str, Any], user_id: str) -> dict[str, Any]:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO devrag_active_sources (
                    user_id, upload_id, source_type, source_name, filename, url, chunk_filename, activated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (user_id) DO UPDATE SET
                    upload_id = EXCLUDED.upload_id,
                    source_type = EXCLUDED.source_type,
                    source_name = EXCLUDED.source_name,
                    filename = EXCLUDED.filename,
                    url = EXCLUDED.url,
                    chunk_filename = EXCLUDED.chunk_filename,
                    activated_at = NOW()
                RETURNING upload_id, source_type, source_name, filename, url,
                          chunk_filename, user_id, activated_at
                """,
                (
                    user_id,
                    source["upload_id"],
                    source["source_type"],
                    source["source_name"],
                    source.get("filename"),
                    source.get("url"),
                    source.get("chunk_filename"),
                ),
            )
            row = cur.fetchone()
        conn.commit()

    return {
        "upload_id": row["upload_id"],
        "source_type": row["source_type"],
        "source_name": row["source_name"],
        "filename": row["filename"],
        "url": row["url"],
        "chunk_filename": row["chunk_filename"],
        "user_id": row["user_id"],
        "activated_at": row["activated_at"].isoformat() if row["activated_at"] else None,
    }


def pg_clear_active_source(user_id: str) -> None:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM devrag_active_sources WHERE user_id = %s", (user_id,))
        conn.commit()


def pg_delete_source(upload_id: str, user_id: str) -> dict[str, Any]:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*)::int AS cnt FROM devrag_chunks WHERE user_id = %s AND upload_id = %s",
                (user_id, upload_id),
            )
            vector_count = (cur.fetchone() or {}).get("cnt", 0)

            cur.execute(
                "DELETE FROM devrag_sources WHERE user_id = %s AND upload_id = %s RETURNING upload_id",
                (user_id, upload_id),
            )
            deleted = cur.fetchone()
        conn.commit()

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge source not found.",
        )

    next_active_source = pg_get_active_source(user_id)
    if not next_active_source:
        remaining = pg_list_sources(user_id)["sources"]
        if remaining:
            next_active_source = pg_set_active_source(remaining[0], user_id)

    return {
        "status": "success",
        "message": "Knowledge source deleted.",
        "deleted_upload_id": upload_id,
        "deleted_vectors": vector_count,
        "active_source": next_active_source,
    }


def pg_reset_user_vectors(user_id: str) -> dict[str, Any]:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM devrag_sources WHERE user_id = %s", (user_id,))
            deleted_sources = cur.rowcount or 0
        conn.commit()

    return {
        "status": "success",
        "message": "Your Supabase knowledge base was reset successfully.",
        "collection": "devrag_chunks",
        "deleted_sources": deleted_sources,
    }


def pg_get_indexed_documents(
    *,
    user_id: str,
    upload_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            if upload_ids:
                cur.execute(
                    """
                    SELECT id, text, metadata
                    FROM devrag_chunks
                    WHERE user_id = %s AND upload_id = ANY(%s)
                    """,
                    (user_id, upload_ids),
                )
            else:
                cur.execute(
                    """
                    SELECT id, text, metadata
                    FROM devrag_chunks
                    WHERE user_id = %s
                    """,
                    (user_id,),
                )
            rows = cur.fetchall()

    return [
        {
            "id": row["id"],
            "text": row["text"] or "",
            "metadata": row["metadata"] or {},
        }
        for row in rows
    ]


def pg_query_vectors(
    *,
    query_embedding: list[float],
    user_id: str,
    limit: int,
    upload_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    vec_literal = format_pgvector(query_embedding)

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            if upload_ids:
                cur.execute(
                    """
                    SELECT id, text, metadata, (embedding <=> %s::vector) AS distance
                    FROM devrag_chunks
                    WHERE user_id = %s AND upload_id = ANY(%s)
                    ORDER BY embedding <=> %s::vector ASC
                    LIMIT %s
                    """,
                    (vec_literal, user_id, upload_ids, vec_literal, limit),
                )
            else:
                cur.execute(
                    """
                    SELECT id, text, metadata, (embedding <=> %s::vector) AS distance
                    FROM devrag_chunks
                    WHERE user_id = %s
                    ORDER BY embedding <=> %s::vector ASC
                    LIMIT %s
                    """,
                    (vec_literal, user_id, vec_literal, limit),
                )
            rows = cur.fetchall()

    matches = []
    for row in rows:
        distance = float(row["distance"])
        metadata = row["metadata"] or {}
        similarity = round(max(0.0, 1.0 - distance), 4)
        matches.append(
            {
                "id": row["id"],
                "text": row["text"] or "",
                "metadata": metadata,
                "distance": round(distance, 6),
                "similarity_score": similarity,
                "source_name": metadata.get("source_name"),
                "source_type": metadata.get("source_type"),
            }
        )
    return matches


def pg_record_query_event(event: dict[str, Any], user_id: str) -> dict[str, Any]:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO devrag_query_history (
                    id, user_id, timestamp, question, search_mode, scope,
                    found_answer, retrieved_count, vector_candidates, bm25_candidates,
                    hybrid_both_hits, top_similarity, avg_similarity,
                    retrieval_latency_ms, llm_latency_ms, total_latency_ms,
                    sources_used, active_source_name
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s::jsonb, %s
                )
                """,
                (
                    event["id"],
                    user_id,
                    event["timestamp"],
                    event["question"],
                    event["search_mode"],
                    event["scope"],
                    event["found_answer"],
                    event["retrieved_count"],
                    event["vector_candidates"],
                    event["bm25_candidates"],
                    event["hybrid_both_hits"],
                    event["top_similarity"],
                    event["avg_similarity"],
                    event["retrieval_latency_ms"],
                    event["llm_latency_ms"],
                    event["total_latency_ms"],
                    json.dumps(event["sources_used"]),
                    event["active_source_name"],
                ),
            )
        conn.commit()
    return event


def pg_load_query_history(user_id: str, limit: int = 200) -> list[dict[str, Any]]:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, timestamp, question, search_mode, scope,
                       found_answer, retrieved_count, vector_candidates, bm25_candidates,
                       hybrid_both_hits, top_similarity, avg_similarity,
                       retrieval_latency_ms, llm_latency_ms, total_latency_ms,
                       sources_used, active_source_name
                FROM devrag_query_history
                WHERE user_id = %s
                ORDER BY timestamp DESC
                LIMIT %s
                """,
                (user_id, limit),
            )
            rows = cur.fetchall()

    return [
        {
            **row,
            "timestamp": row["timestamp"].isoformat() if row["timestamp"] else None,
            "sources_used": row["sources_used"] or [],
        }
        for row in rows
    ]


def pg_clear_query_history(user_id: str) -> dict[str, Any]:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM devrag_query_history WHERE user_id = %s", (user_id,))
        conn.commit()
    return {
        "status": "success",
        "message": "Query analytics history cleared.",
    }
