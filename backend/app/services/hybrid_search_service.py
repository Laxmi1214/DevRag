import math
import re
from collections import Counter
from typing import Any

BM25_K1 = 1.5
BM25_B = 0.75
RRF_K = 60
DEFAULT_VECTOR_WEIGHT = 1.0
DEFAULT_BM25_WEIGHT = 1.0

TOKEN_PATTERN = re.compile(r"--?[a-zA-Z0-9]+|[a-zA-Z0-9]+(?:[._:/-][a-zA-Z0-9]+)*")
CAMEL_BOUNDARY_PATTERN = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
SPLIT_PATTERN = re.compile(r"[._:/-]+")


def tokenize_for_bm25(text: str) -> list[str]:
    """Developer-friendly tokenizer that keeps exact code tokens and split sub-tokens."""
    if not text:
        return []

    tokens: list[str] = []
    for raw_token in TOKEN_PATTERN.findall(text):
        lowered = raw_token.lower()
        tokens.append(lowered)

        # Also index sub-tokens for snake_case, kebab-case, dotted paths, and camelCase.
        camel_split = CAMEL_BOUNDARY_PATTERN.sub(" ", raw_token)
        parts = [part.lower() for part in SPLIT_PATTERN.split(camel_split.replace(" ", "-")) if part]
        if len(parts) > 1:
            tokens.extend(parts)

    return tokens


def rank_chunks_bm25(
    query: str,
    documents: list[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    """Score candidate documents using Okapi BM25 with non-negative Lucene-style IDF."""
    query_tokens = tokenize_for_bm25(query)
    if not query_tokens or not documents:
        return []

    query_term_set = set(query_tokens)
    tokenized_docs = [tokenize_for_bm25(doc.get("text", "")) for doc in documents]
    doc_lengths = [len(tokens) for tokens in tokenized_docs]
    total_docs = len(documents)
    avg_doc_length = (sum(doc_lengths) / total_docs) if total_docs else 1.0

    doc_term_freqs = [Counter(tokens) for tokens in tokenized_docs]
    doc_frequencies: dict[str, int] = {}
    for term in query_term_set:
        doc_frequencies[term] = sum(1 for freqs in doc_term_freqs if freqs.get(term, 0) > 0)

    scored: list[dict[str, Any]] = []
    for index, doc in enumerate(documents):
        freqs = doc_term_freqs[index]
        doc_len = doc_lengths[index]
        score = 0.0

        for term in query_term_set:
            tf = freqs.get(term, 0)
            if tf <= 0:
                continue

            df = doc_frequencies[term]
            idf = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))
            numerator = tf * (BM25_K1 + 1.0)
            denominator = tf + BM25_K1 * (1.0 - BM25_B + BM25_B * (doc_len / max(avg_doc_length, 1.0)))
            score += idf * (numerator / denominator)

        if score > 0:
            metadata = doc.get("metadata") or {}
            scored.append(
                {
                    "id": doc["id"],
                    "text": doc.get("text", ""),
                    "metadata": metadata,
                    "bm25_score": round(score, 4),
                    "source_name": metadata.get("source_name"),
                    "source_type": metadata.get("source_type"),
                }
            )

    scored.sort(key=lambda item: item["bm25_score"], reverse=True)
    return scored[:limit]


def fuse_results_rrf(
    vector_matches: list[dict[str, Any]],
    bm25_matches: list[dict[str, Any]],
    limit: int,
    vector_weight: float = DEFAULT_VECTOR_WEIGHT,
    bm25_weight: float = DEFAULT_BM25_WEIGHT,
    rrf_k: int = RRF_K,
) -> list[dict[str, Any]]:
    """Combine dense vector and BM25 rankings using Reciprocal Rank Fusion."""
    fused: dict[str, dict[str, Any]] = {}

    for rank, match in enumerate(vector_matches, start=1):
        chunk_id = match["id"]
        entry = fused.setdefault(
            chunk_id,
            {
                "id": chunk_id,
                "text": match.get("text", ""),
                "metadata": match.get("metadata") or {},
                "source_name": match.get("source_name"),
                "source_type": match.get("source_type"),
                "distance": None,
                "similarity_score": None,
                "bm25_score": None,
                "vector_rank": None,
                "bm25_rank": None,
                "rrf_score": 0.0,
                "matched_by": [],
            },
        )
        entry["distance"] = match.get("distance")
        entry["similarity_score"] = match.get("similarity_score")
        entry["vector_rank"] = rank
        entry["rrf_score"] += vector_weight / (rrf_k + rank)
        if "vector" not in entry["matched_by"]:
            entry["matched_by"].append("vector")

    for rank, match in enumerate(bm25_matches, start=1):
        chunk_id = match["id"]
        entry = fused.setdefault(
            chunk_id,
            {
                "id": chunk_id,
                "text": match.get("text", ""),
                "metadata": match.get("metadata") or {},
                "source_name": match.get("source_name"),
                "source_type": match.get("source_type"),
                "distance": None,
                "similarity_score": None,
                "bm25_score": None,
                "vector_rank": None,
                "bm25_rank": None,
                "rrf_score": 0.0,
                "matched_by": [],
            },
        )
        entry["bm25_score"] = match.get("bm25_score")
        entry["bm25_rank"] = rank
        entry["rrf_score"] += bm25_weight / (rrf_k + rank)
        if "bm25" not in entry["matched_by"]:
            entry["matched_by"].append("bm25")

    ranked = list(fused.values())
    for item in ranked:
        item["rrf_score"] = round(item["rrf_score"], 5)

    ranked.sort(
        key=lambda item: (
            item["rrf_score"],
            item["similarity_score"] if item["similarity_score"] is not None else -1.0,
            item["bm25_score"] if item["bm25_score"] is not None else -1.0,
        ),
        reverse=True,
    )
    return ranked[:limit]
