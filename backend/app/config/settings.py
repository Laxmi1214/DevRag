from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    PROJECT_NAME: str = "HireLens AI"
    API_VERSION: str = "0.1.0"
    API_PREFIX: str = "/api"
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]
    UPLOAD_DIR: str = "uploads"
    PDF_UPLOAD_DIR: str = "uploads/pdfs"
    IMAGE_UPLOAD_DIR: str = "uploads/images"
    URL_UPLOAD_DIR: str = "uploads/urls"
    TEXT_PREVIEW_LIMIT: int = 1200
    CHUNK_UPLOAD_DIR: str = "uploads/chunks"
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 150
    EMBEDDING_MODEL_NAME: str = "all-MiniLM-L6-v2"
    EMBEDDING_BACKEND: str = "local"
    HF_TOKEN: str | None = None
    CHROMA_DB_DIR: str = "C:/tmp/devrag-chroma"
    CHROMA_COLLECTION_NAME: str = "devrag_chunks"
    VECTOR_BACKEND: str = "chroma"
    SUPABASE_DB_URL: str | None = None
    EMBEDDING_DIMENSIONS: int = 384
    VECTOR_QUERY_LIMIT: int = 5
    GROQ_API_KEY: str | None = None
    GROQ_MODEL_NAME: str = "openai/gpt-oss-120b"
    GROQ_TEMPERATURE: float = 0.2
    OCR_LANGUAGES: list[str] = ["en"]
    CRAWL_TIMEOUT_SECONDS: float = 15.0
    CRAWL_USER_AGENT: str = "DevRagBot/0.1"
    GOOGLE_CLIENT_ID: str | None = None
    JWT_SECRET: str | None = None
    JWT_EXPIRE_HOURS: int = 168
    MAX_PDF_UPLOAD_MB: int = 10
    MAX_IMAGE_UPLOAD_MB: int = 5
    RAG_RATE_LIMIT_PER_MIN: int = 20
    UPLOAD_RATE_LIMIT_PER_MIN: int = 10

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
