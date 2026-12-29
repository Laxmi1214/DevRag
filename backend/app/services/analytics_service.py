import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.services.source_service import list_sources
from app.services.storage_service import resolve_backend_path

QUERY_HISTORY_FILE = "uploads/query_history.json"
MAX_HISTORY_ITEMS = 200


def record_query_event(
    *,
    question: str,
    search_mode: str,
    scope: str,
    chunks: list[dict[str, Any]],
    retrieval_latency_ms: float,
    llm_latency_ms: float,
    total_latency_ms: float,
    vector_candidates: int,
    bm25_candidates: int,
    active_source_name: str | None = None,
) -> dict[str, Any]:
    similarity_scores = [
        float(chunk["similarity_score"])
        for chunk in chunks
        if isinstance(chunk.get("similarity_score"), (int, float))
    ]
    hybrid_both_hits = sum(
        1
        for chunk in chunks
        if "vector" in (chunk.get("matched_by") or []) and "bm25" in (chunk.get("matched_by") or [])
    )
    sources_used = list(
        dict.fromkeys(
            str(chunk.get("source_name") or (chunk.get("metadata") or {}).get("source_name") or "Source")
            for chunk in chunks
        )
    )

    event = {
        "id": uuid4().hex[:12],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "question": question,
        "search_mode": search_mode,
        "scope": scope,
        "found_answer": len(chunks) > 0,
        "retrieved_count": len(chunks),
        "vector_candidates": vector_candidates,
        "bm25_candidates": bm25_candidates,
        "hybrid_both_hits": hybrid_both_hits,
        "top_similarity": round(max(similarity_scores), 4) if similarity_scores else None,
        "avg_similarity": round(sum(similarity_scores) / len(similarity_scores), 4)
        if similarity_scores
        else None,
        "retrieval_latency_ms": round(retrieval_latency_ms, 1),
        "llm_latency_ms": round(llm_latency_ms, 1),
        "total_latency_ms": round(total_latency_ms, 1),
        "sources_used": sources_used,
        "active_source_name": active_source_name,
    }

    history = load_query_history()
    history.insert(0, event)
    save_query_history(history[:MAX_HISTORY_ITEMS])
    return event


def get_overview_analytics() -> dict[str, Any]:
    source_data = list_sources()
    sources = source_data.get("sources") or []
    indexed_sources = [s for s in sources if s.get("is_indexed")]
    unindexed_sources = [s for s in sources if not s.get("is_indexed")]

    type_counts: dict[str, dict[str, int]] = {
        "pdf": {"sources": 0, "chunks": 0},
        "url": {"sources": 0, "chunks": 0},
        "image": {"sources": 0, "chunks": 0},
    }
    for source in indexed_sources:
        stype = source.get("source_type")
        if stype in type_counts:
            type_counts[stype]["sources"] += 1
            type_counts[stype]["chunks"] += int(source.get("indexed_chunks") or 0)

    total_indexed_chunks = sum(int(s.get("indexed_chunks") or 0) for s in indexed_sources)
    total_chunks = sum(int(s.get("chunk_count") or 0) for s in sources)

    history = load_query_history()
    total_questions = len(history)

    mode_counts = {"hybrid": 0, "vector": 0, "bm25": 0}
    source_usage: Counter[str] = Counter()
    total_latency_values: list[float] = []
    retrieval_latency_values: list[float] = []
    similarity_values: list[float] = []
    answered_count = 0
    hybrid_total_retrieved = 0
    hybrid_both_total = 0

    for item in history:
        mode = item.get("search_mode", "hybrid")
        if mode in mode_counts:
            mode_counts[mode] += 1

        if item.get("found_answer"):
            answered_count += 1

        if isinstance(item.get("total_latency_ms"), (int, float)):
            total_latency_values.append(float(item["total_latency_ms"]))
        if isinstance(item.get("retrieval_latency_ms"), (int, float)):
            retrieval_latency_values.append(float(item["retrieval_latency_ms"]))
        if isinstance(item.get("top_similarity"), (int, float)):
            similarity_values.append(float(item["top_similarity"]))

        if mode == "hybrid":
            hybrid_total_retrieved += int(item.get("retrieved_count") or 0)
            hybrid_both_total += int(item.get("hybrid_both_hits") or 0)

        for name in item.get("sources_used") or []:
            source_usage[name] += 1

    most_queried_sources = [
        {"name": name, "count": count} for name, count in source_usage.most_common(5)
    ]

    latency_trend = [
        {
            "id": item["id"],
            "label": (item.get("question") or "")[:24],
            "retrieval_ms": item.get("retrieval_latency_ms") or 0,
            "ai_ms": item.get("llm_latency_ms") or 0,
            "total_ms": item.get("total_latency_ms") or 0,
            "mode": item.get("search_mode") or "hybrid",
        }
        for item in reversed(history[:8])
    ]

    return {
        "status": "success",
        "library": {
            "total_sources": len(sources),
            "indexed_sources": len(indexed_sources),
            "unindexed_sources": len(unindexed_sources),
            "total_chunks": total_chunks,
            "indexed_chunks": total_indexed_chunks,
            "by_type": type_counts,
            "active_source": source_data.get("active_source"),
        },
        "usage": {
            "total_questions": total_questions,
            "answer_rate": round(answered_count / total_questions, 4) if total_questions else None,
            "avg_latency_ms": round(sum(total_latency_values) / len(total_latency_values), 1)
            if total_latency_values
            else None,
            "avg_retrieval_ms": round(sum(retrieval_latency_values) / len(retrieval_latency_values), 1)
            if retrieval_latency_values
            else None,
            "avg_similarity": round(sum(similarity_values) / len(similarity_values), 4)
            if similarity_values
            else None,
            "hybrid_agreement_rate": round(hybrid_both_total / hybrid_total_retrieved, 4)
            if hybrid_total_retrieved
            else None,
            "mode_counts": mode_counts,
        },
        "most_queried_sources": most_queried_sources,
        "latency_trend": latency_trend,
        "recent_activity": history[:8],
    }


def clear_query_history() -> dict[str, Any]:
    path = get_query_history_path()
    path.unlink(missing_ok=True)
    return {
        "status": "success",
        "message": "Query analytics history cleared.",
    }


def load_query_history() -> list[dict[str, Any]]:
    path = get_query_history_path()
    if not path.exists():
        return []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def save_query_history(history: list[dict[str, Any]]) -> None:
    path = get_query_history_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, indent=2), encoding="utf-8")


def get_query_history_path() -> Path:
    return resolve_backend_path(QUERY_HISTORY_FILE)
