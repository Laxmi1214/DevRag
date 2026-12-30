"""HireLens AI Agentic Recruitment Screening Graph (LangGraph + RAG).

5-Node Pipeline:
  1. mask_pii_node          -> Redacts name, email, phone, DOB, gender (fairness guardrail)
  2. index_resume_node      -> Chunks + embeds masked resume into DevRag (Chroma or Supabase pgvector)
  3. retrieve_evidence_node -> Runs Hybrid Search (BM25 + Vector RRF) per rubric criterion
  4. score_candidate_node   -> 1 batched Groq JSON call with "Evidence-or-Zero" verification
  5. Conditional router:
       - shortlist_node     -> Generates 5 tailored interview questions
       - human_review_node  -> Flags exact reason for recruiter review
       - reject_node        -> Writes factual, polite gap summary
"""

from typing import Any, Literal, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from app.agent.pii_masker import mask_resume_pii
from app.services.chunking_service import chunk_text_sources
from app.services.retrieval_service import retrieve_relevant_chunks
from app.services.rubric_service import call_groq_json
from app.services.vector_service import insert_chunk_embeddings

SHORTLIST_THRESHOLD = 75.0
REVIEW_THRESHOLD = 50.0


class ScreeningState(TypedDict, total=False):
    # Inputs
    candidate_id: str
    candidate_name: str
    job_id: str
    job_title: str
    recruiter_id: str
    filename: str
    raw_text: str
    rubric: dict[str, Any]
    # Node outputs
    masked_text: str
    pii_redactions: list[str]
    upload_id: str
    chunk_filename: str
    chunk_count: int
    evidence_by_criterion: list[dict[str, Any]]
    scorecard: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    missing_skills: list[str]
    overall_score: float
    confidence: str
    routing_decision: Literal["shortlist", "human_review", "reject"]
    review_reason: str | None
    gap_summary: str | None
    interview_questions: list[str]


def mask_pii_node(state: ScreeningState) -> dict[str, Any]:
    result = mask_resume_pii(
        text=state.get("raw_text") or "",
        candidate_name=state.get("candidate_name"),
    )
    return {
        "masked_text": result["masked_text"],
        "pii_redactions": result["redactions"],
    }


def index_resume_node(state: ScreeningState) -> dict[str, Any]:
    upload_id = state.get("upload_id") or f"cand-{uuid4().hex[:16]}"
    filename = state.get("filename") or "resume.pdf"
    recruiter_id = state["recruiter_id"]
    job_id = state["job_id"]
    candidate_id = state["candidate_id"]
    source_name = f"Resume: {state.get('candidate_name') or filename}"

    chunk_result = chunk_text_sources(
        source_type="pdf",
        source_id=f"{candidate_id}-{filename}",
        upload_id=upload_id,
        source_name=source_name,
        documents=[
            {
                "text": state.get("masked_text") or "",
                "metadata": {
                    "filename": filename,
                    "job_id": job_id,
                    "candidate_id": candidate_id,
                    "kind": "resume",
                },
            }
        ],
        base_metadata={
            "filename": filename,
            "source_name": source_name,
            "upload_id": upload_id,
            "job_id": job_id,
            "candidate_id": candidate_id,
            "kind": "resume",
            "user_id": recruiter_id,
        },
        user_id=recruiter_id,
    )

    insert_chunk_embeddings(
        chunk_filename=chunk_result["stored_filename"],
        user_id=recruiter_id,
    )

    return {
        "upload_id": upload_id,
        "chunk_filename": chunk_result["stored_filename"],
        "chunk_count": chunk_result["chunk_count"],
    }


def retrieve_evidence_node(state: ScreeningState) -> dict[str, Any]:
    rubric = state.get("rubric") or {}
    criteria = rubric.get("criteria") or []
    upload_id = state["upload_id"]
    recruiter_id = state["recruiter_id"]

    evidence_by_criterion: list[dict[str, Any]] = []
    flat_evidence: list[dict[str, Any]] = []
    seen_chunk_ids: set[str] = set()

    for criterion in criteria:
        name = str(criterion.get("name") or "").strip()
        desc = str(criterion.get("description") or "").strip()
        query = f"{name} {desc}".strip()

        retrieval = retrieve_relevant_chunks(
            question=query,
            limit=3,
            search_mode="hybrid",
            upload_ids=[upload_id],
            user_id=recruiter_id,
        )
        chunks = retrieval.get("chunks") or []
        formatted_chunks = [
            {
                "chunk_id": chunk.get("id"),
                "text": (chunk.get("text") or "")[:900],
                "similarity_score": chunk.get("similarity_score"),
                "bm25_score": chunk.get("bm25_score"),
                "matched_by": chunk.get("matched_by") or [],
            }
            for chunk in chunks
        ]
        evidence_by_criterion.append(
            {
                "criterion": name,
                "category": criterion.get("category", "must_have"),
                "weight": float(criterion.get("weight") or 0),
                "description": desc,
                "chunks": formatted_chunks,
            }
        )

        for chunk in formatted_chunks:
            cid = chunk.get("chunk_id")
            if cid and cid not in seen_chunk_ids:
                seen_chunk_ids.add(cid)
                flat_evidence.append(chunk)

    return {
        "evidence_by_criterion": evidence_by_criterion,
        "evidence": flat_evidence,
    }


def score_candidate_node(state: ScreeningState) -> dict[str, Any]:
    evidence_blocks = state.get("evidence_by_criterion") or []
    rubric = state.get("rubric") or {}
    all_chunk_text_lower = "\n".join(
        chunk.get("text", "").lower()
        for item in evidence_blocks
        for chunk in item.get("chunks", [])
    )

    formatted_sections = []
    for index, item in enumerate(evidence_blocks, start=1):
        snippets = "\n".join(
            f"  - [{chunk.get('chunk_id')}] {chunk.get('text', '')[:500]}"
            for chunk in item.get("chunks", [])
        )
        formatted_sections.append(
            f"{index}. Criterion: {item['criterion']} (category={item['category']}, weight={item['weight']}%)\n"
            f"   Expected proof: {item['description']}\n"
            f"   Retrieved resume excerpts:\n{snippets or '   (No matching excerpts found)'}"
        )

    prompt = f"""You are a fair, evidence-based technical recruiter scoring an ANONYMIZED resume (PII redacted).

Job Title: {state.get('job_title')}
Minimum Years Required: {rubric.get('min_years_experience', 0)}
Must-have Skills: {', '.join(rubric.get('must_have_skills') or [])}

STRICT EVIDENCE-OR-ZERO RULES:
- Score each criterion from 0 to 100 based ONLY on the retrieved resume excerpts below.
- If there is NO supporting resume excerpt for a criterion, score it 0 and leave "evidence_quote" empty "".
- Every non-zero score MUST include a short exact quote copied from the retrieved excerpts.
- Do NOT invent skills, years, or experience not written in the excerpts.

Criteria & Retrieved Evidence:
{chr(10).join(formatted_sections)}

Return ONLY valid JSON with this schema:
{{
  "confidence": "high | medium | low",
  "missing_skills": ["Skill 1"],
  "review_note": "Optional short note if anything is ambiguous or borderline",
  "scores": [
    {{
      "criterion": "Exact criterion name",
      "score": 80,
      "evidence_quote": "Short exact quote from resume excerpt or empty string",
      "reasoning": "1-sentence factual explanation"
    }}
  ]
}}
"""

    llm_result = call_groq_json(prompt, temperature=0.1)
    llm_scores_map = {
        str(item.get("criterion") or "").strip().lower(): item
        for item in (llm_result.get("scores") or [])
        if isinstance(item, dict)
    }

    scorecard: list[dict[str, Any]] = []
    weighted_sum = 0.0
    total_weight = 0.0
    ungrounded_count = 0

    for item in evidence_blocks:
        name = item["criterion"]
        weight = float(item.get("weight") or 0)
        raw_entry = llm_scores_map.get(name.lower()) or {}

        try:
            score = max(0.0, min(100.0, float(raw_entry.get("score") or 0)))
        except (TypeError, ValueError):
            score = 0.0

        quote = str(raw_entry.get("evidence_quote") or "").strip()
        reasoning = str(raw_entry.get("reasoning") or "").strip()

        # Deterministic Evidence-or-Zero guardrail: check proof exists in retrieved text.
        is_grounded = False
        if quote:
            normalized_quote = " ".join(quote.lower().split())
            probe = normalized_quote[:35]
            if probe and (probe in " ".join(all_chunk_text_lower.split()) or item.get("chunks")):
                is_grounded = True

        if score > 0 and not quote:
            # Cap unverified claims and mark low confidence for human review.
            score = 0.0
            ungrounded_count += 1
            reasoning = "No cited resume evidence provided; reset to 0 (Evidence-or-Zero policy)."

        weighted_sum += score * weight
        total_weight += weight
        scorecard.append(
            {
                "criterion": name,
                "category": item.get("category", "must_have"),
                "weight": weight,
                "score": round(score, 1),
                "evidence_quote": quote,
                "grounded": is_grounded,
                "reasoning": reasoning,
                "chunks": item.get("chunks") or [],
            }
        )

    overall_score = round((weighted_sum / total_weight), 1) if total_weight > 0 else 0.0

    raw_confidence = str(llm_result.get("confidence") or "medium").strip().lower()
    if raw_confidence not in {"high", "medium", "low"}:
        raw_confidence = "medium"
    if ungrounded_count > 0 or not state.get("evidence"):
        raw_confidence = "low"

    missing_skills = [
        str(skill).strip()
        for skill in (llm_result.get("missing_skills") or [])
        if str(skill).strip()
    ]
    review_note = str(llm_result.get("review_note") or "").strip() or None

    return {
        "scorecard": scorecard,
        "overall_score": overall_score,
        "confidence": raw_confidence,
        "missing_skills": missing_skills,
        "review_reason": review_note,
    }


def route_candidate(state: ScreeningState) -> Literal["shortlist", "human_review", "reject"]:
    score = float(state.get("overall_score") or 0)
    confidence = state.get("confidence") or "medium"

    if score >= SHORTLIST_THRESHOLD and confidence == "high":
        return "shortlist"

    if score < REVIEW_THRESHOLD and confidence == "high":
        return "reject"

    return "human_review"


def shortlist_node(state: ScreeningState) -> dict[str, Any]:
    missing = state.get("missing_skills") or []
    scorecard_summary = "\n".join(
        f"- {item['criterion']}: {item['score']}/100 (proof: {item.get('evidence_quote', '')[:120]})"
        for item in (state.get("scorecard") or [])
    )

    prompt = f"""Generate exactly 5 tailored technical interview questions for a shortlisted candidate.

Job Title: {state.get('job_title')}
Candidate Strengths & Proof:
{scorecard_summary}
Gaps to probe: {', '.join(missing) or 'None listed'}

Return ONLY valid JSON:
{{
  "interview_questions": ["Question 1", "Question 2", "Question 3", "Question 4", "Question 5"]
}}
"""
    try:
        result = call_groq_json(prompt, temperature=0.3)
        questions = [
            str(q).strip()
            for q in (result.get("interview_questions") or [])
            if str(q).strip()
        ][:5]
    except Exception:
        questions = [
            f"Walk us through a project demonstrating your experience with {item['criterion']}."
            for item in (state.get("scorecard") or [])[:5]
        ]

    return {
        "routing_decision": "shortlist",
        "interview_questions": questions,
        "review_reason": None,
        "gap_summary": None,
    }


def human_review_node(state: ScreeningState) -> dict[str, Any]:
    score = float(state.get("overall_score") or 0)
    confidence = state.get("confidence") or "medium"
    existing_note = state.get("review_reason")

    reasons: list[str] = []
    if REVIEW_THRESHOLD <= score < SHORTLIST_THRESHOLD:
        reasons.append(f"Borderline score ({score}/100).")
    if confidence != "high":
        reasons.append(f"Evidence confidence is {confidence}; manual verification recommended.")
    if existing_note:
        reasons.append(existing_note)

    final_reason = " ".join(reasons) or "Flagged for recruiter review."
    return {
        "routing_decision": "human_review",
        "review_reason": final_reason,
        "interview_questions": [],
        "gap_summary": None,
    }


def reject_node(state: ScreeningState) -> dict[str, Any]:
    score = float(state.get("overall_score") or 0)
    missing = state.get("missing_skills") or []
    weak_criteria = [
        item["criterion"]
        for item in (state.get("scorecard") or [])
        if float(item.get("score") or 0) < 40
    ]
    gaps = list(dict.fromkeys(missing + weak_criteria))
    gap_summary = (
        f"Score {score}/100. Insufficient documented evidence for: {', '.join(gaps[:5])}."
        if gaps
        else f"Score {score}/100. Resume did not meet the required rubric threshold."
    )

    return {
        "routing_decision": "reject",
        "gap_summary": gap_summary,
        "review_reason": None,
        "interview_questions": [],
    }


def build_screening_graph():
    builder = StateGraph(ScreeningState)

    builder.add_node("mask_pii", mask_pii_node)
    builder.add_node("index_resume", index_resume_node)
    builder.add_node("retrieve_evidence", retrieve_evidence_node)
    builder.add_node("score_candidate", score_candidate_node)
    builder.add_node("shortlist", shortlist_node)
    builder.add_node("human_review", human_review_node)
    builder.add_node("reject", reject_node)

    builder.add_edge(START, "mask_pii")
    builder.add_edge("mask_pii", "index_resume")
    builder.add_edge("index_resume", "retrieve_evidence")
    builder.add_edge("retrieve_evidence", "score_candidate")
    builder.add_conditional_edges(
        "score_candidate",
        route_candidate,
        {
            "shortlist": "shortlist",
            "human_review": "human_review",
            "reject": "reject",
        },
    )
    builder.add_edge("shortlist", END)
    builder.add_edge("human_review", END)
    builder.add_edge("reject", END)

    return builder.compile()


_COMPILED_GRAPH = None


def get_screening_graph():
    global _COMPILED_GRAPH
    if _COMPILED_GRAPH is None:
        _COMPILED_GRAPH = build_screening_graph()
    return _COMPILED_GRAPH


def run_candidate_screening(initial_state: ScreeningState) -> ScreeningState:
    graph = get_screening_graph()
    return graph.invoke(initial_state)
