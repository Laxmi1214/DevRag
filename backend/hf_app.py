"""Hugging Face Spaces (Gradio + ZeroGPU) entrypoint for DevRag.

Hosts the real interactive DevRag Gradio UI at "/" while exposing all existing
FastAPI routes (/api/health, /api/upload/*, /api/sources, /api/rag/answer,
/api/analytics/overview, /docs) for the Vercel frontend.

Named hf_app.py (not app.py) so it does not shadow the backend/app/ package.
"""

import os
from pathlib import Path

# Redirect writable directories to /tmp for Hugging Face Spaces containers.
DATA_ROOT = Path("/tmp/devrag-data")
os.environ.setdefault("UPLOAD_DIR", str(DATA_ROOT / "uploads"))
os.environ.setdefault("PDF_UPLOAD_DIR", str(DATA_ROOT / "uploads" / "pdfs"))
os.environ.setdefault("IMAGE_UPLOAD_DIR", str(DATA_ROOT / "uploads" / "images"))
os.environ.setdefault("URL_UPLOAD_DIR", str(DATA_ROOT / "uploads" / "urls"))
os.environ.setdefault("CHUNK_UPLOAD_DIR", str(DATA_ROOT / "uploads" / "chunks"))
os.environ.setdefault("CHROMA_DB_DIR", str(DATA_ROOT / "chroma"))
os.environ.setdefault("HF_HOME", "/tmp/huggingface")
os.environ.setdefault("TORCH_HOME", "/tmp/torch")
os.environ.setdefault("EASYOCR_MODULE_PATH", "/tmp/easyocr")

import gradio as gr
import uvicorn

try:
    import spaces

    gpu_decorator = spaces.GPU
except ImportError:
    def gpu_decorator(fn):
        return fn

from app.main import app as fastapi_app
from app.services.ocr_service import extract_image_text
from app.services.rag_service import generate_grounded_answer
from app.services.source_service import list_sources


@gpu_decorator
def run_ocr_demo(image_path: str | None) -> str:
    """Run EasyOCR on an uploaded image using ZeroGPU."""
    if not image_path:
        return "Please upload an image first."
    return extract_image_text(Path(image_path))


@gpu_decorator
def run_chat_demo(question: str, search_mode: str) -> str:
    """Generate a grounded RAG answer using embeddings + Groq."""
    cleaned = (question or "").strip()
    if not cleaned:
        return "Please enter a question."

    result = generate_grounded_answer(
        question=cleaned,
        search_mode=search_mode,
        upload_ids=[],
    )
    answer = result.get("answer", "")
    citations = result.get("source_citations") or []

    if not citations:
        return answer

    lines = [answer, "", "---", "**Sources:**"]
    for citation in citations:
        label = citation.get("source_name") or citation.get("label") or "Source"
        lines.append(f"- [Source {citation.get('source_number')}] {label}")
    return "\n".join(lines)


def get_sources_status() -> str:
    data = list_sources()
    sources = data.get("sources") or []
    indexed = [source for source in sources if source.get("is_indexed")]
    if not indexed:
        return "No indexed sources yet. Upload a PDF, image, or URL from the DevRag frontend."

    lines = [f"**{len(indexed)} indexed source(s):**"]
    for source in indexed:
        lines.append(f"- `{source.get('source_type')}` {source.get('source_name')} ({source.get('indexed_chunks')} chunks)")
    return "\n".join(lines)


with gr.Blocks(title="DevRag Backend") as demo:
    gr.Markdown(
        "# DevRag Backend API\n"
        "FastAPI endpoints are live at `/api/*` (docs at `/docs`). "
        "You can also test DevRag directly below."
    )

    with gr.Tab("Ask Indexed Docs"):
        question_input = gr.Textbox(label="Question", placeholder="Ask about your indexed docs...")
        mode_input = gr.Radio(
            choices=["hybrid", "vector", "bm25"],
            value="hybrid",
            label="Search Mode",
        )
        ask_button = gr.Button("Ask", variant="primary")
        answer_output = gr.Markdown(label="Answer")
        ask_button.click(fn=run_chat_demo, inputs=[question_input, mode_input], outputs=answer_output)

    with gr.Tab("Image OCR (ZeroGPU)"):
        image_input = gr.Image(type="filepath", label="Upload screenshot or scanned note")
        ocr_button = gr.Button("Extract Text", variant="primary")
        ocr_output = gr.Textbox(label="Extracted Text", lines=8)
        ocr_button.click(fn=run_ocr_demo, inputs=image_input, outputs=ocr_output)

    with gr.Tab("Status"):
        refresh_button = gr.Button("Refresh Indexed Sources")
        status_output = gr.Markdown(value="Click refresh to check indexed sources.")
        refresh_button.click(fn=get_sources_status, inputs=[], outputs=status_output)

app = gr.mount_gradio_app(fastapi_app, demo, path="/")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "7860")))
