from typing import Literal

from pydantic import BaseModel


class GoogleAuthRequest(BaseModel):
    credential: str


class RubricCriterion(BaseModel):
    name: str
    category: Literal["must_have", "nice_to_have", "experience", "education", "domain"] = "must_have"
    weight: float
    description: str = ""


class JobRubric(BaseModel):
    summary: str = ""
    min_years_experience: float = 0
    must_have_skills: list[str] = []
    nice_to_have_skills: list[str] = []
    criteria: list[RubricCriterion] = []


class RubricPreviewRequest(BaseModel):
    title: str
    jd_text: str


class JobCreateRequest(BaseModel):
    title: str
    jd_text: str
    company: str | None = None
    location: str | None = None
    rubric: JobRubric | None = None


class JobUpdateRequest(BaseModel):
    title: str | None = None
    company: str | None = None
    location: str | None = None
    jd_text: str | None = None
    status: Literal["open", "closed"] | None = None
    rubric: JobRubric | None = None


class CandidateReviewRequest(BaseModel):
    decision: Literal["shortlist", "human_review", "reject"]
    notes: str | None = None
