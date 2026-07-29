FROM python:3.11-slim

# System libraries required by opencv (used by easyocr) and PyMuPDF
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces run containers as a non-root user
RUN useradd -m -u 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH"

WORKDIR /app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY --chown=user . .

# Storage paths inside the container (ephemeral unless persistent storage is enabled on the Space)
ENV UPLOAD_DIR=/app/data/uploads \
    PDF_UPLOAD_DIR=/app/data/uploads/pdfs \
    IMAGE_UPLOAD_DIR=/app/data/uploads/images \
    URL_UPLOAD_DIR=/app/data/uploads/urls \
    CHUNK_UPLOAD_DIR=/app/data/uploads/chunks \
    CHROMA_DB_DIR=/app/data/chroma

EXPOSE 7860

# Render injects $PORT at runtime; falls back to 7860 for Hugging Face Spaces / local docker run
CMD python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}
