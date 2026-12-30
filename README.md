# HireLens AI

**Evidence-Backed Agentic Recruitment Screening Platform (`LangGraph + Hybrid RAG + Supabase pgvector`)**

HireLens AI transforms traditional keyword-based ATS filtering into a transparent, bias-reduced, multi-recruiter hiring platform. Recruiters create a job once, get an AI-generated hiring rubric, and screen candidates automatically through **bulk resume uploads** or a **shareable public apply link**.

Every candidate score is backed by **exact cited resume quotes** (Evidence-or-Zero policy), PII is masked before evaluation, and borderline or low-confidence profiles are automatically routed to **Human Review** instead of being unfairly rejected.

---

## Live Deployment

- **Frontend (Vercel):** https://dev-rag-nine.vercel.app
- **Backend API (Render):** https://hirelens-ai-w6pq.onrender.com
- **API Docs (Swagger):** https://hirelens-ai-w6pq.onrender.com/docs

> **Note:** The Render Free backend sleeps after inactivity; the first request after idle may take ~30–50 seconds to wake up.

---

## Key Features

- **Multi-Recruiter Google OAuth Workspace** — Real Google ID token verification (`google-auth`) + signed HS256 JWT sessions. Every HR account has strictly isolated jobs, candidates, rubrics, and vectors.
- **AI Job Description → Hiring Rubric** — Converts pasted JDs into structured JSON rubrics (must-have skills, nice-to-haves, minimum years, editable criteria weights normalized to exactly `100%`).
- **Dual Automated Intake (100% Free):**
  - **Bulk Resume Upload:** Drag & drop up to 20 PDF/image resumes at once with instant `202 Accepted` queueing and live auto-refresh.
  - **Public Apply Link (`/apply/:jobId`):** Candidates apply directly from any device with zero login required.
- **Bias-Reduced PII Masking** — Redacts candidate name, email, phone numbers (international/Indian/US formats), LinkedIn URLs, DOB, gender, and marital status prior to AI scoring.
- **Hybrid RAG Evidence Retrieval** — Combines **Okapi BM25** (developer-friendly tokenizer for skills, tools, and exact terms) with **384-dim Vector Search** (`ChromaDB` locally or `Supabase pgvector` with HNSW index in production) fused via **Reciprocal Rank Fusion (RRF)**.
- **Evidence-or-Zero Scoring** — Deterministic Python weighted score calculation + strict proof verification. Claims without a cited resume excerpt are reset to `0` and flagged for human review.
- **LangGraph Conditional Routing:**
  - `Shortlist` (`score >= 75` & `high` confidence) → auto-generates **5 tailored interview questions**.
  - `Human Review` (`score 50–74` or `medium/low` confidence) → pauses with clear review rationale.
  - `Reject` (`score < 50` & `high` confidence) → generates a factual gap summary.
- **Human-in-the-Loop Override** — Recruiters can override any AI decision (`Shortlist` / `Keep in Review` / `Reject`) with notes stored persistently in Postgres.
- **Production Hardening:**
  - Per-user & per-IP sliding-window rate limiting (`429` + `Retry-After`)
  - Upload file size caps (10 MB PDF / 5 MB image)
  - Groq `429` fallback chain (`openai/gpt-oss-120b` → `qwen/qwen3.8-27b` → `openai/gpt-oss-20b`) with retry backoff
  - Lightweight Render Free mode (`requirements-render.txt` + `EMBEDDING_BACKEND=lite`) keeping memory under ~100 MB on 512 MB RAM

---

## Architecture

```mermaid
flowchart TD
    HR["Recruiter (Google OAuth)"] --> Job["Create Job + Paste JD"]
    Job --> Rubric["AI Rubric Extractor (Weights = 100%)"]
    Rubric --> Bulk["Bulk Upload (up to 20 Resumes)"]
    Rubric --> Link["Public Apply Link (/apply/:jobId)"]

    Cand["Candidate (No Login)"] --> Link
    Bulk --> Queue["Async Background Queue"]
    Link --> Queue

    subgraph Graph["LangGraph 5-Node Screening Pipeline"]
        direction TB
        N1["1. mask_pii (Anonymize Resume)"]
        N2["2. index_resume (Chunks + 384-dim Vectors)"]
        N3["3. retrieve_evidence (BM25 + Vector RRF)"]
        N4["4. score_candidate (Evidence-or-Zero JSON)"]
        N5{"5. Conditional Router"}
        N1 --> N2 --> N3 --> N4 --> N5
    end

    Queue --> N1
    N5 -->|"Score >= 75 & High Confidence"| S["Shortlist + 5 Interview Qs"]
    N5 -->|"Borderline / Low Confidence"| R["Human Review Queue"]
    N5 -->|"Score < 50 & High Confidence"| X["Reject + Gap Summary"]

    S --> DB["Supabase Postgres + pgvector"]
    R --> DB
    X --> DB
    DB --> UI["HireLens AI Dashboard & Review Panel"]
```

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | React 19, Vite 7, Tailwind CSS 3, React Router 7 |
| **Backend** | FastAPI (Python 3.11), Pydantic Settings, HTTPX |
| **Agent Orchestration** | LangGraph (`StateGraph` with conditional routing) |
| **LLM** | Groq API (`openai/gpt-oss-120b` with fallback models) |
| **Retrieval & Search** | Okapi BM25 + Cosine Vector Search + Reciprocal Rank Fusion (RRF) |
| **Embeddings** | Pluggable: `local` (`all-MiniLM-L6-v2`), `hf_api` (HF Inference API), or `lite` (384-dim feature-hashed) |
| **Database & Vectors** | Supabase PostgreSQL + `pgvector` (HNSW cosine index) / ChromaDB (local fallback) |
| **Document Parsing** | PyMuPDF (PDF text extraction), EasyOCR (local image OCR) |
| **Auth & Security** | Google Identity Services OAuth 2.0 + HS256 JWT + Rate Limiting |
| **Hosting** | Vercel (Frontend), Render (Backend), Supabase (Database) |

---

## Project Structure

```text
DevRag/
├── frontend/
│   ├── vercel.json
│   └── src/
│       ├── api.js
│       ├── App.jsx
│       ├── context/AuthContext.jsx
│       ├── components/
│       │   ├── Navbar.jsx
│       │   └── Sidebar.jsx
│       └── pages/
│           ├── Login.jsx          # Google OAuth sign-in
│           ├── Home.jsx           # Hiring Overview & funnel dashboard
│           ├── Jobs.jsx           # Jobs list & AI rubric builder
│           ├── JobDetail.jsx      # Bulk upload, ranked table & review panel
│           └── Apply.jsx          # Public candidate application portal
├── backend/
│   ├── requirements.txt           # Full local requirements
│   ├── requirements-render.txt    # Lean requirements for Render Free (512 MB)
│   ├── supabase/schema.sql        # Postgres + pgvector schema (6 tables)
│   └── app/
│       ├── main.py
│       ├── config/settings.py
│       ├── agent/
│       │   ├── pii_masker.py
│       │   └── screening_graph.py
│       ├── routes/
│       │   ├── auth.py
│       │   ├── jobs.py
│       │   ├── candidates.py
│       │   └── health.py
│       ├── services/
│       │   ├── auth_service.py
│       │   ├── candidates_service.py
│       │   ├── chunking_service.py
│       │   ├── embedding_service.py
│       │   ├── hybrid_search_service.py
│       │   ├── jobs_service.py
│       │   ├── ocr_service.py
│       │   ├── rate_limit_service.py
│       │   ├── retrieval_service.py
│       │   ├── rubric_service.py
│       │   ├── screening_pipeline_service.py
│       │   ├── storage_service.py
│       │   ├── supabase_store.py
│       │   └── vector_service.py
│       └── utils/schemas.py
└── README.md
```

---

## API Endpoints

### Public
- `GET /api/health` — Service health check
- `GET /api/auth/config` — Public Google OAuth client configuration
- `POST /api/auth/google` — Verify Google ID token & issue JWT session
- `GET /api/public/jobs/{job_id}` — Safe public job details for candidates
- `POST /api/public/jobs/{job_id}/apply` — Public candidate resume submission (`202 Accepted`)

### Protected (`Authorization: Bearer <token>`)
- `GET /api/auth/me` — Current signed-in recruiter profile
- `GET /api/jobs/dashboard` — Overview KPIs, funnel & recent candidates
- `POST /api/jobs/rubric-preview` — AI JD → Hiring Rubric preview
- `POST /api/jobs` — Create a job
- `GET /api/jobs` — List recruiter's jobs with funnel counts
- `GET /api/jobs/{job_id}` — Get a single job
- `PATCH /api/jobs/{job_id}` — Update job status, details, or rubric
- `DELETE /api/jobs/{job_id}` — Delete a job (cascades candidates & vectors)
- `GET /api/jobs/{job_id}/candidates` — Ranked candidates & funnel summary
- `POST /api/jobs/{job_id}/candidates/bulk` — Bulk upload up to 20 resumes (`202 Accepted`)
- `PATCH /api/candidates/{candidate_id}/review` — Human-in-the-loop override & notes
- `DELETE /api/candidates/{candidate_id}` — Remove a candidate & resume vectors

---

## Local Setup

### 1. Backend
```bash
cd backend
cp .env.example .env
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### 2. Frontend
```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`.

---

## Environment Variables

### Backend (`backend/.env` / Render)
| Variable | Purpose |
| :--- | :--- |
| `GROQ_API_KEY` | Groq API key for rubric extraction, scoring & interview questions |
| `GROQ_MODEL_NAME` | Primary Groq model (default: `openai/gpt-oss-120b`) |
| `GOOGLE_CLIENT_ID` | Google OAuth 2.0 Web Client ID |
| `JWT_SECRET` | Random secret key for signing HS256 session tokens |
| `CORS_ORIGINS` | JSON array of allowed origins (e.g. `["https://dev-rag-nine.vercel.app"]`) |
| `VECTOR_BACKEND` | `supabase` (production) or `chroma` (local default) |
| `SUPABASE_DB_URL` | Supabase Pooler PostgreSQL URI (URL-encode special chars like `@` → `%40`) |
| `EMBEDDING_BACKEND` | `local` (sentence-transformers), `hf_api` (cloud), or `lite` (Render Free 512 MB) |
| `HF_TOKEN` | Optional Hugging Face token when `EMBEDDING_BACKEND=hf_api` |

### Frontend (`frontend/.env` / Vercel)
| Variable | Purpose |
| :--- | :--- |
| `VITE_API_BASE_URL` | Backend base URL ending in `/api` (no trailing slash) |

---

## Future Improvements

- Persistent raw PDF storage via Supabase Storage / S3
- Background worker queue (Redis + ARQ/Celery) for high-volume enterprise bulk screening
- Candidate email status notifications
- Team workspaces (multiple recruiters collaborating on the same job)
- Side-by-side candidate comparison view & CSV export
