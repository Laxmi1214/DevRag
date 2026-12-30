-- DevRag Phase 2 Schema: Supabase Postgres + pgvector
-- Run this once in Supabase Dashboard -> SQL Editor -> New Query -> Run.

-- 1. Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Uploaded knowledge sources (isolated per user_id)
CREATE TABLE IF NOT EXISTS devrag_sources (
    upload_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (source_type IN ('pdf', 'image', 'url')),
    source_name TEXT NOT NULL,
    filename TEXT,
    stored_filename TEXT,
    url TEXT,
    chunk_filename TEXT,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_devrag_sources_user_created
    ON devrag_sources (user_id, created_at DESC);

-- 3. Text chunks + 384-dim embeddings (all-MiniLM-L6-v2)
-- ON DELETE CASCADE ensures deleting a source atomically removes all its chunks & vectors.
CREATE TABLE IF NOT EXISTS devrag_chunks (
    id TEXT PRIMARY KEY,
    upload_id TEXT NOT NULL REFERENCES devrag_sources (upload_id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding vector(384) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_devrag_chunks_user_upload
    ON devrag_chunks (user_id, upload_id);

-- HNSW cosine similarity index for fast vector search
CREATE INDEX IF NOT EXISTS idx_devrag_chunks_embedding_hnsw
    ON devrag_chunks USING hnsw (embedding vector_cosine_ops);

-- 4. Active source pointer per user
CREATE TABLE IF NOT EXISTS devrag_active_sources (
    user_id TEXT PRIMARY KEY,
    upload_id TEXT NOT NULL REFERENCES devrag_sources (upload_id) ON DELETE CASCADE,
    source_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    filename TEXT,
    url TEXT,
    chunk_filename TEXT,
    activated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Per-user chat & retrieval analytics history (powers Overview charts)
CREATE TABLE IF NOT EXISTS devrag_query_history (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    question TEXT NOT NULL,
    search_mode TEXT NOT NULL DEFAULT 'hybrid',
    scope TEXT NOT NULL DEFAULT 'active',
    found_answer BOOLEAN NOT NULL DEFAULT FALSE,
    retrieved_count INTEGER NOT NULL DEFAULT 0,
    vector_candidates INTEGER NOT NULL DEFAULT 0,
    bm25_candidates INTEGER NOT NULL DEFAULT 0,
    hybrid_both_hits INTEGER NOT NULL DEFAULT 0,
    top_similarity DOUBLE PRECISION,
    avg_similarity DOUBLE PRECISION,
    retrieval_latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0,
    llm_latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0,
    total_latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0,
    sources_used JSONB NOT NULL DEFAULT '[]'::jsonb,
    active_source_name TEXT
);

CREATE INDEX IF NOT EXISTS idx_devrag_query_history_user_time
    ON devrag_query_history (user_id, timestamp DESC);

-- =====================================================================
-- HireProof (Agentic Recruitment Screening) Tables
-- =====================================================================

-- 6. Jobs & AI-generated hiring rubrics (isolated per recruiter_id)
CREATE TABLE IF NOT EXISTS recruitment_jobs (
    job_id TEXT PRIMARY KEY,
    recruiter_id TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT,
    location TEXT,
    jd_text TEXT NOT NULL,
    rubric JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_recruitment_jobs_recruiter_created
    ON recruitment_jobs (recruiter_id, created_at DESC);

-- 7. Candidates & grounded screening results (ready for Steps 2-4)
CREATE TABLE IF NOT EXISTS recruitment_candidates (
    candidate_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES recruitment_jobs (job_id) ON DELETE CASCADE,
    recruiter_id TEXT NOT NULL,
    name TEXT NOT NULL,
    email TEXT,
    source TEXT NOT NULL DEFAULT 'bulk' CHECK (source IN ('bulk', 'apply_link')),
    filename TEXT,
    upload_id TEXT,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'screening', 'screened', 'failed')),
    routing_decision TEXT CHECK (routing_decision IN ('shortlist', 'human_review', 'reject')),
    overall_score DOUBLE PRECISION,
    confidence TEXT,
    scorecard JSONB NOT NULL DEFAULT '[]'::jsonb,
    evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    missing_skills JSONB NOT NULL DEFAULT '[]'::jsonb,
    interview_questions JSONB NOT NULL DEFAULT '[]'::jsonb,
    review_reason TEXT,
    gap_summary TEXT,
    hr_decision TEXT CHECK (hr_decision IN ('shortlist', 'human_review', 'reject')),
    hr_notes TEXT,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    screened_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_recruitment_candidates_job_score
    ON recruitment_candidates (job_id, overall_score DESC NULLS LAST, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_recruitment_candidates_recruiter
    ON recruitment_candidates (recruiter_id, created_at DESC);
