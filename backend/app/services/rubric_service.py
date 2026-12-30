import json
import re
import time
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config.settings import settings

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
FALLBACK_GROQ_MODELS = ["qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
VALID_CATEGORIES = {"must_have", "nice_to_have", "experience", "education", "domain"}


def call_groq_json(prompt: str, *, temperature: float = 0.1) -> dict[str, Any]:
    """Call Groq with JSON output mode, retry backoff, and fallback models on 429."""
    api_key = settings.GROQ_API_KEY
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GROQ_API_KEY is not configured.",
        )

    models_to_try = [settings.GROQ_MODEL_NAME]
    for fallback in FALLBACK_GROQ_MODELS:
        if fallback not in models_to_try:
            models_to_try.append(fallback)

    last_error: str | None = None
    for round_index in range(2):
        for model in models_to_try:
            try:
                response = httpx.post(
                    GROQ_CHAT_COMPLETIONS_URL,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": temperature,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=60.0,
                )
                if response.status_code == 429:
                    last_error = extract_groq_error_message(response)
                    continue
                response.raise_for_status()
                data = response.json()
                raw_content = (
                    data["choices"][0]["message"]["content"].strip()
                    if data.get("choices")
                    else ""
                )
                return parse_json_object(raw_content)
            except httpx.HTTPStatusError as exc:
                last_error = extract_groq_error_message(exc.response)
                if exc.response.status_code == 429:
                    continue
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Groq API error ({exc.response.status_code}): {last_error}",
                ) from exc
            except httpx.HTTPError as exc:
                last_error = str(exc)
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Groq API request failed.",
                ) from exc

        if round_index == 0:
            time.sleep(3.0)

    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Groq API rate limit reached across all fallback models: {last_error}",
    )


def extract_rubric_from_jd(title: str, jd_text: str) -> dict[str, Any]:
    cleaned_title = (title or "").strip()
    cleaned_jd = (jd_text or "").strip()

    if len(cleaned_title) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job title must be at least 2 characters.",
        )
    if len(cleaned_jd) < 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Paste a longer job description (at least 30 characters).",
        )

    prompt = f"""You are a hiring architect converting a Job Description into a structured screening rubric.

Return ONLY valid JSON matching this exact schema:
{{
  "summary": "1-sentence role summary",
  "min_years_experience": 0,
  "must_have_skills": ["Skill 1", "Skill 2"],
  "nice_to_have_skills": ["Skill 3"],
  "criteria": [
    {{
      "name": "Short criterion name",
      "category": "must_have | nice_to_have | experience | education | domain",
      "weight": 25,
      "description": "What concrete resume evidence proves this criterion"
    }}
  ]
}}

Rules:
- Extract 4 to 7 clear, measurable criteria.
- Criteria weights MUST be positive numbers that sum to exactly 100.
- Avoid biased attributes (age, gender, location, college prestige, photo). Focus purely on skills, projects, and experience.
- Extract concise skill names (e.g., "Python", "FastAPI", "PostgreSQL", "Docker").

Job Title: {cleaned_title}

Job Description:
{cleaned_jd[:8000]}
"""

    raw = call_groq_json(prompt, temperature=0.1)
    return normalize_rubric(raw, fallback_title=cleaned_title)


def normalize_rubric(raw: dict[str, Any], fallback_title: str = "Role") -> dict[str, Any]:
    summary = str(raw.get("summary") or f"Screening rubric for {fallback_title}.").strip()

    try:
        min_years = max(0.0, round(float(raw.get("min_years_experience") or 0), 1))
    except (TypeError, ValueError):
        min_years = 0.0

    must_have = _clean_string_list(raw.get("must_have_skills"))
    nice_to_have = _clean_string_list(raw.get("nice_to_have_skills"))

    raw_criteria = raw.get("criteria") if isinstance(raw.get("criteria"), list) else []
    criteria: list[dict[str, Any]] = []
    for item in raw_criteria[:10]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        category = str(item.get("category") or "must_have").strip().lower()
        if category not in VALID_CATEGORIES:
            category = "must_have"
        try:
            weight = max(0.0, float(item.get("weight") or 0))
        except (TypeError, ValueError):
            weight = 0.0
        description = str(item.get("description") or "").strip()
        criteria.append(
            {
                "name": name,
                "category": category,
                "weight": weight,
                "description": description,
            }
        )

    if not criteria:
        defaults = must_have[:4] or ["Core Technical Skills", "Relevant Experience", "Problem Solving"]
        equal_weight = round(100.0 / len(defaults), 1)
        criteria = [
            {
                "name": skill,
                "category": "must_have",
                "weight": equal_weight,
                "description": f"Demonstrated resume evidence of {skill}.",
            }
            for skill in defaults
        ]

    # Normalize weights so they always sum to exactly 100.
    total_weight = sum(item["weight"] for item in criteria)
    if total_weight <= 0:
        equal = round(100.0 / len(criteria), 1)
        for item in criteria:
            item["weight"] = equal
    else:
        for item in criteria:
            item["weight"] = round((item["weight"] / total_weight) * 100.0, 1)

    rounding_diff = round(100.0 - sum(item["weight"] for item in criteria), 1)
    if criteria and rounding_diff != 0:
        criteria[0]["weight"] = round(max(0.0, criteria[0]["weight"] + rounding_diff), 1)

    return {
        "summary": summary,
        "min_years_experience": min_years,
        "must_have_skills": must_have,
        "nice_to_have_skills": nice_to_have,
        "criteria": criteria,
    }


def parse_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass

    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="AI returned an invalid JSON response. Please try again.",
    )


def _clean_string_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        text = str(item or "").strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            result.append(text)
    return result


def extract_groq_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
        message = (payload.get("error") or {}).get("message")
        if isinstance(message, str) and message.strip():
            return message.strip()
    except ValueError:
        pass
    return f"Request failed with status {response.status_code}."
