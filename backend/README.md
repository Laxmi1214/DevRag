---
title: DevRag Backend
emoji: 📚
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# DevRag Backend

FastAPI backend for the DevRag documentation assistant. See the main project
README at the repository root for full details.

API docs are available at `/docs` once the Space is running.

## Required Space secrets

Set these under Space Settings → Repository secrets:

- `GROQ_API_KEY` — your Groq API key
- `CORS_ORIGINS` — JSON array of allowed frontend origins, e.g. `["https://your-frontend.vercel.app"]`

## Storage note

Uploaded files and the ChromaDB vector store are written to `/app/data` inside
the container. On the free tier this storage is ephemeral — it resets whenever
the Space restarts or is rebuilt. Enable persistent storage in Space settings
if you need uploads to survive restarts.
