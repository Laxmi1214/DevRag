import logging
import time
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config.settings import settings
from app.services.analytics_service import record_query_event
from app.services.retrieval_service import retrieve_relevant_chunks

logger = logging.getLogger(__name__)
GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"


def generate_grounded_answer(
    question: str,
    limit: int | None = None,
    search_mode: str = "hybrid",
    upload_ids: list[str] | None = None,
) -> dict[str, Any]:
    total_start = time.perf_counter()
    retrieval_start = time.perf_counter()
    retrieval_result = retrieve_relevant_chunks(
        question,
        limit=limit,
        search_mode=search_mode,
        upload_ids=upload_ids,
    )
    retrieval_latency_ms = round((time.perf_counter() - retrieval_start) * 1000.0, 1)
    chunks = retrieval_result["chunks"]
    active_source = retrieval_result.get("active_source")

    if not chunks:
        total_latency_ms = round((time.perf_counter() - total_start) * 1000.0, 1)
        safely_record_query(
            question=retrieval_result["question"],
            search_mode=retrieval_result["search_mode"],
            scope=retrieval_result["scope"],
            chunks=[],
            retrieval_latency_ms=retrieval_latency_ms,
            llm_latency_ms=0.0,
            total_latency_ms=total_latency_ms,
            vector_candidates=retrieval_result["vector_candidates"],
            bm25_candidates=retrieval_result["bm25_candidates"],
            active_source_name=(active_source or {}).get("source_name"),
        )
        return {
            "status": "success",
            "question": retrieval_result["question"],
            "answer": "I could not find relevant context in the indexed documentation.",
            "retrieved_sources": [],
            "source_citations": [],
            "search_mode": retrieval_result["search_mode"],
            "scope": retrieval_result["scope"],
            "upload_ids": retrieval_result["upload_ids"],
            "corpus_chunks": retrieval_result["corpus_chunks"],
            "vector_candidates": retrieval_result["vector_candidates"],
            "bm25_candidates": retrieval_result["bm25_candidates"],
            "retrieval_latency_ms": retrieval_latency_ms,
            "llm_latency_ms": 0.0,
            "total_latency_ms": total_latency_ms,
            "active_source": active_source,
            "metadata_filter": retrieval_result.get("metadata_filter"),
            "collection": retrieval_result["collection"],
            "embedding_model": retrieval_result["embedding_model"],
            "generation_model": settings.GROQ_MODEL_NAME,
        }

    prompt = build_rag_prompt(question=retrieval_result["question"], chunks=chunks)
    llm_start = time.perf_counter()
    answer = call_groq(prompt)
    llm_latency_ms = round((time.perf_counter() - llm_start) * 1000.0, 1)
    total_latency_ms = round((time.perf_counter() - total_start) * 1000.0, 1)
    citations = build_source_citations(chunks)

    safely_record_query(
        question=retrieval_result["question"],
        search_mode=retrieval_result["search_mode"],
        scope=retrieval_result["scope"],
        chunks=chunks,
        retrieval_latency_ms=retrieval_latency_ms,
        llm_latency_ms=llm_latency_ms,
        total_latency_ms=total_latency_ms,
        vector_candidates=retrieval_result["vector_candidates"],
        bm25_candidates=retrieval_result["bm25_candidates"],
        active_source_name=(active_source or {}).get("source_name"),
    )

    return {
        "status": "success",
        "question": retrieval_result["question"],
        "answer": answer,
        "retrieved_sources": chunks,
        "source_citations": citations,
        "search_mode": retrieval_result["search_mode"],
        "scope": retrieval_result["scope"],
        "upload_ids": retrieval_result["upload_ids"],
        "corpus_chunks": retrieval_result["corpus_chunks"],
        "vector_candidates": retrieval_result["vector_candidates"],
        "bm25_candidates": retrieval_result["bm25_candidates"],
        "retrieval_latency_ms": retrieval_latency_ms,
        "llm_latency_ms": llm_latency_ms,
        "total_latency_ms": total_latency_ms,
        "collection": retrieval_result["collection"],
        "embedding_model": retrieval_result["embedding_model"],
        "generation_model": settings.GROQ_MODEL_NAME,
        "active_source": active_source,
        "metadata_filter": retrieval_result.get("metadata_filter"),
    }


def safely_record_query(**kwargs: Any) -> None:
    try:
        record_query_event(**kwargs)
    except Exception:
        logger.debug("Failed to record query analytics event.", exc_info=True)


def build_rag_prompt(question: str, chunks: list[dict[str, Any]]) -> str:
    context_blocks = []

    for index, chunk in enumerate(chunks, start=1):
        metadata = chunk.get("metadata", {})
        source_label = format_source_label(index, metadata)
        score_line = f"Similarity score: {chunk.get('similarity_score')}"
        if chunk.get("bm25_score") is not None:
            score_line += f" | BM25 score: {chunk.get('bm25_score')}"
        if chunk.get("rrf_score") is not None:
            score_line += f" | RRF score: {chunk.get('rrf_score')}"
        context_blocks.append(
            "\n".join(
                [
                    f"[Source {index}] {source_label}",
                    score_line,
                    "Content:",
                    chunk.get("text", ""),
                ]
            )
        )

    context = "\n\n---\n\n".join(context_blocks)

    return f"""You are DevRag, a documentation question-answering assistant.

Answer the user's question using only the provided retrieved documentation context.

Rules:
- Ground every factual claim in the provided context.
- Cite sources inline using bracket citations like [Source 1] or [Source 2].
- If the context does not contain enough information, say so clearly.
- Do not mention Gemini, embeddings, vector databases, or internal implementation details.
- Keep the answer concise and useful.

Question:
{question}

Retrieved documentation context:
{context}

Grounded answer:
"""


def call_groq(prompt: str) -> str:
    api_key = settings.GROQ_API_KEY

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GROQ_API_KEY is not configured.",
        )

    try:
        response = httpx.post(
            GROQ_CHAT_COMPLETIONS_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": settings.GROQ_MODEL_NAME,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": settings.GROQ_TEMPERATURE,
            },
            timeout=60.0,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=build_groq_error_message(exc),
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Groq API request failed.",
        ) from exc

    data = response.json()
    text = data["choices"][0]["message"]["content"].strip() if data.get("choices") else None

    if not text:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Groq API returned an empty response.",
        )

    return text


def build_source_citations(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    citations = []

    for index, chunk in enumerate(chunks, start=1):
        metadata = chunk.get("metadata", {})
        citations.append(
            {
                "source_number": index,
                "chunk_id": chunk.get("id"),
                "label": format_source_label(index, metadata),
                "source_type": metadata.get("source_type"),
                "source_name": metadata.get("source_name"),
                "upload_id": metadata.get("upload_id"),
                "filename": metadata.get("filename"),
                "page_number": metadata.get("page_number"),
                "url": metadata.get("url"),
                "chunk_filename": metadata.get("chunk_filename"),
                "similarity_score": chunk.get("similarity_score"),
                "bm25_score": chunk.get("bm25_score"),
                "rrf_score": chunk.get("rrf_score"),
                "vector_rank": chunk.get("vector_rank"),
                "bm25_rank": chunk.get("bm25_rank"),
                "matched_by": chunk.get("matched_by", []),
            }
        )

    return citations


def format_source_label(index: int, metadata: dict[str, Any]) -> str:
    source_type = metadata.get("source_type", "source")
    filename = metadata.get("filename")
    page_number = metadata.get("page_number")
    url = metadata.get("url")

    if url:
        return f"{source_type}: {url}"

    if filename and page_number:
        return f"{source_type}: {filename}, page {page_number}"

    if filename:
        return f"{source_type}: {filename}"

    return f"Source {index}"


def build_groq_error_message(exc: httpx.HTTPStatusError) -> str:
    status_code = exc.response.status_code
    api_message = extract_groq_error_detail(exc.response)

    if status_code == 429:
        base = "Groq API rate limit or quota exceeded. Check your Groq Console usage and limits."
        return f"{base} ({api_message})" if api_message else base

    if status_code in (401, 403):
        base = "Groq API authentication failed. Check that GROQ_API_KEY is valid."
        return f"{base} ({api_message})" if api_message else base

    if api_message:
        return f"Groq API request failed ({status_code}): {api_message}"

    return f"Groq API request failed with status {status_code}."


def extract_groq_error_detail(response: httpx.Response) -> str | None:
    try:
        payload = response.json()
    except ValueError:
        return None

    error = payload.get("error")
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str) and message.strip():
            return message.strip()

    return None
