import hashlib
import math
import re
from functools import lru_cache
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config.settings import settings

HF_EMBEDDING_URL = (
    "https://router.huggingface.co/hf-inference/models/"
    "sentence-transformers/all-MiniLM-L6-v2/pipeline/feature-extraction"
)
TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9+#._-]*")


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    backend = (settings.EMBEDDING_BACKEND or "local").strip().lower()

    if backend == "hf_api":
        return _embed_via_hf_api(texts)

    if backend == "lite":
        return [_embed_lite(text, settings.EMBEDDING_DIMENSIONS) for text in texts]

    # Default "local" mode: lazy-import sentence-transformers; fall back to lite if not installed.
    try:
        model = _get_local_embedding_model()
        embeddings = model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()
    except ImportError:
        return [_embed_lite(text, settings.EMBEDDING_DIMENSIONS) for text in texts]


@lru_cache(maxsize=1)
def _get_local_embedding_model() -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(settings.EMBEDDING_MODEL_NAME)


def _embed_via_hf_api(texts: list[str]) -> list[list[float]]:
    token = (settings.HF_TOKEN or "").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="HF_TOKEN is required when EMBEDDING_BACKEND=hf_api.",
        )

    try:
        response = httpx.post(
            HF_EMBEDDING_URL,
            headers={"Authorization": f"Bearer {token}"},
            json={"inputs": texts, "options": {"wait_for_model": True}},
            timeout=30.0,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Hugging Face embedding API failed: {exc}",
        ) from exc

    if not isinstance(payload, list) or len(payload) != len(texts):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unexpected embedding response format from Hugging Face API.",
        )

    return [_normalize_vector([float(x) for x in vec]) for vec in payload]


def _embed_lite(text: str, dims: int = 384) -> list[float]:
    """Ultra-lightweight deterministic 384-dim feature-hashed embedding (zero PyTorch RAM)."""
    vector = [0.0] * dims
    tokens = [tok.lower() for tok in TOKEN_RE.findall(text or "")]

    if not tokens:
        return vector

    features: list[tuple[str, float]] = []
    for tok in tokens:
        features.append((f"w:{tok}", 1.5))
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append((f"c:{tok[i:i+3]}", 0.35))
    for i in range(len(tokens) - 1):
        features.append((f"b:{tokens[i]}_{tokens[i+1]}", 0.75))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % dims
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vector[bucket] += sign * weight

    return _normalize_vector(vector)


def _normalize_vector(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0.0:
        return values
    return [v / norm for v in values]
