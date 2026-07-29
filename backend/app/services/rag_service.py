from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config.settings import settings
from app.services.retrieval_service import retrieve_relevant_chunks

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"


def generate_grounded_answer(question: str, limit: int | None = None) -> dict[str, Any]:
    retrieval_result = retrieve_relevant_chunks(question, limit)
    chunks = retrieval_result["chunks"]

    if not chunks:
        return {
            "status": "success",
            "question": question,
            "answer": "I could not find relevant context in the indexed documentation.",
            "retrieved_sources": [],
            "source_citations": [],
            "active_source": retrieval_result.get("active_source"),
            "metadata_filter": retrieval_result.get("metadata_filter"),
            "collection": retrieval_result["collection"],
            "embedding_model": retrieval_result["embedding_model"],
            "generation_model": settings.GROQ_MODEL_NAME,
        }

    prompt = build_rag_prompt(question=question, chunks=chunks)
    answer = call_groq(prompt)
    citations = build_source_citations(chunks)

    return {
        "status": "success",
        "question": retrieval_result["question"],
        "answer": answer,
        "retrieved_sources": chunks,
        "source_citations": citations,
        "collection": retrieval_result["collection"],
        "embedding_model": retrieval_result["embedding_model"],
        "generation_model": settings.GROQ_MODEL_NAME,
        "active_source": retrieval_result.get("active_source"),
        "metadata_filter": retrieval_result.get("metadata_filter"),
    }


def build_rag_prompt(question: str, chunks: list[dict[str, Any]]) -> str:
    context_blocks = []

    for index, chunk in enumerate(chunks, start=1):
        metadata = chunk.get("metadata", {})
        source_label = format_source_label(index, metadata)
        context_blocks.append(
            "\n".join(
                [
                    f"[Source {index}] {source_label}",
                    f"Similarity score: {chunk.get('similarity_score')}",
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

    if status_code == 429:
        return "Groq API rate limit or quota exceeded. Check your Groq Console usage and limits."

    if status_code in (401, 403):
        return "Groq API authentication failed. Check that GROQ_API_KEY is valid."

    return f"Groq API request failed with status {status_code}."
