---
title: DevRag Backend
emoji: 📚
colorFrom: blue
colorTo: purple
sdk: gradio
app_file: hf_app.py
app_port: 7860
pinned: false
---

# DevRag Backend

FastAPI + Gradio backend for the DevRag documentation assistant. See the main
project README at the repository root for full details.

API docs are available at `/docs` once the Space is running, and the interactive
demo UI is served at `/`.

## Required Space secrets

Set these under Space Settings → Variables and secrets:

- `GROQ_API_KEY` — your Groq API key
- `GROQ_MODEL_NAME` — e.g. `openai/gpt-oss-120b`
- `CORS_ORIGINS` — JSON array of allowed frontend origins, e.g. `["https://your-frontend.vercel.app"]`

## Storage note

Uploaded files, model caches, and ChromaDB vectors are written to `/tmp/devrag-data`
on Hugging Face Spaces. Free tier storage is ephemeral — it resets whenever the
Space restarts or is rebuilt.
