from typing import Literal

from pydantic import BaseModel, HttpUrl

SearchMode = Literal["hybrid", "vector", "bm25"]


class UrlIngestionRequest(BaseModel):
    url: HttpUrl


class VectorInsertRequest(BaseModel):
    chunk_filename: str | None = None
    reindex: bool = True


class VectorQueryRequest(BaseModel):
    query: str
    limit: int | None = None


class SemanticRetrievalRequest(BaseModel):
    question: str
    limit: int | None = None
    search_mode: SearchMode = "hybrid"
    upload_ids: list[str] | None = None


class RagGenerationRequest(BaseModel):
    question: str
    limit: int | None = None
    search_mode: SearchMode = "hybrid"
    upload_ids: list[str] | None = None


class ActiveSourceRequest(BaseModel):
    upload_id: str
