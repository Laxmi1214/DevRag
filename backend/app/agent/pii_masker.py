import re
from typing import Any

EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,5}\)[\s.-]?\d{3,5}[\s.-]?\d{3,5}|\d{5}[\s.-]?\d{5}|\d{3}[\s.-]\d{3}[\s.-]\d{4}|\d{10,12})(?!\d)"
)
LINKEDIN_PATTERN = re.compile(r"https?://(?:www\.)?linkedin\.com/[^\s,;)]+", re.IGNORECASE)
DOB_PATTERN = re.compile(
    r"\b(?:dob|date\s*of\s*birth|born)\s*[:\-]?\s*\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b",
    re.IGNORECASE,
)
GENDER_PATTERN = re.compile(
    r"\b(?:gender|sex)\s*[:\-]?\s*(?:male|female|non-binary|other)\b",
    re.IGNORECASE,
)
MARITAL_PATTERN = re.compile(
    r"\b(?:marital\s*status)\s*[:\-]?\s*(?:single|married|unmarried|divorced)\b",
    re.IGNORECASE,
)


def mask_resume_pii(text: str, candidate_name: str | None = None) -> dict[str, Any]:
    """Redact common personal/demographic identifiers before AI screening to reduce bias."""
    masked = text or ""
    redactions: list[str] = []

    if EMAIL_PATTERN.search(masked):
        masked = EMAIL_PATTERN.sub("[EMAIL_REDACTED]", masked)
        redactions.append("email")

    if PHONE_PATTERN.search(masked):
        masked = PHONE_PATTERN.sub("[PHONE_REDACTED]", masked)
        redactions.append("phone")

    if LINKEDIN_PATTERN.search(masked):
        masked = LINKEDIN_PATTERN.sub("[LINKEDIN_REDACTED]", masked)
        redactions.append("linkedin_url")

    if DOB_PATTERN.search(masked):
        masked = DOB_PATTERN.sub("[DOB_REDACTED]", masked)
        redactions.append("dob")

    if GENDER_PATTERN.search(masked):
        masked = GENDER_PATTERN.sub("[GENDER_REDACTED]", masked)
        redactions.append("gender")

    if MARITAL_PATTERN.search(masked):
        masked = MARITAL_PATTERN.sub("[MARITAL_STATUS_REDACTED]", masked)
        redactions.append("marital_status")

    cleaned_name = (candidate_name or "").strip()
    if len(cleaned_name) >= 2:
        name_pattern = re.compile(re.escape(cleaned_name), re.IGNORECASE)
        if name_pattern.search(masked):
            masked = name_pattern.sub("[CANDIDATE]", masked)
            redactions.append("candidate_name")
        else:
            # Also redact individual name tokens (e.g. first/last name) >= 3 chars.
            parts = [part for part in cleaned_name.split() if len(part) >= 3]
            for part in parts:
                part_pattern = re.compile(rf"\b{re.escape(part)}\b", re.IGNORECASE)
                if part_pattern.search(masked):
                    masked = part_pattern.sub("[CANDIDATE]", masked)
                    if "candidate_name" not in redactions:
                        redactions.append("candidate_name")

    return {
        "masked_text": masked,
        "redactions": redactions,
    }
