"""Source-specific parsers.

Each parser takes raw data from one source and returns a ParsedCandidate
with per-field confidence scores. Parsers never raise on malformed
input — they record the problem in parsing_errors and return whatever
they could salvage.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from src.models import FieldValue, NormalizationStatus, ParsedCandidate, SourceType
from src.normalizers import (
    canonicalize_skill,
    normalize_date_to_month,
    normalize_email,
    normalize_location,
    normalize_phone,
)

logger = logging.getLogger(__name__)

# Base reliability score per source type, used as the starting point
# for confidence before normalization-success penalties are applied.
BASE_CONFIDENCE = {
    SourceType.RECRUITER_CSV: 0.9,
    SourceType.ATS: 0.9,
    SourceType.LINKEDIN: 0.85,
    SourceType.RECRUITER_NOTES: 0.6,
    SourceType.RESUME: 0.7,
    SourceType.GITHUB: 0.75,
    SourceType.OTHER: 0.5,
}


def _fv(value, source, confidence, method="direct", status=NormalizationStatus.VALID, original=None):
    return FieldValue(
        value=value,
        source=source,
        confidence=confidence,
        method=method,
        normalization_status=status,
        original_value=original,
    )


# ---------------------------------------------------------------------------
# ATS JSON (structured)
# ---------------------------------------------------------------------------


def parse_ats_json(raw: dict, source_id: str = "ats") -> ParsedCandidate:
    """Parse an ATS export blob. Field names are remapped to canonical names."""
    pc = ParsedCandidate(source_type=SourceType.ATS, source_id=source_id, raw_data=raw)
    base = BASE_CONFIDENCE[SourceType.ATS]

    if not isinstance(raw, dict):
        pc.parsing_errors.append("ATS source is not a JSON object")
        return pc

    try:
        if raw.get("full_name"):
            pc.parsed_fields["full_name"] = _fv(raw["full_name"].strip(), SourceType.ATS, base, "direct")

        emails = raw.get("emails") or []
        for e in emails:
            norm, ok = normalize_email(e)
            if ok:
                pc.parsed_fields.setdefault("emails", _fv([], SourceType.ATS, base, "normalize")).value.append(norm)
            else:
                pc.parsing_errors.append(f"invalid email skipped: {e!r}")

        phones = raw.get("phones") or []
        for p in phones:
            norm, ok = normalize_phone(p)
            if ok:
                pc.parsed_fields.setdefault("phones", _fv([], SourceType.ATS, base, "normalize")).value.append(norm)
            else:
                pc.parsing_errors.append(f"invalid phone skipped: {p!r}")

        if raw.get("current_company"):
            pc.parsed_fields["current_company"] = _fv(raw["current_company"], SourceType.ATS, base)
        if raw.get("title"):
            pc.parsed_fields["headline"] = _fv(raw["title"], SourceType.ATS, base * 0.9, "from_title")

        if raw.get("location"):
            loc, ok = normalize_location(raw["location"])
            status = NormalizationStatus.VALID if ok else NormalizationStatus.FAILED
            pc.parsed_fields["location"] = _fv(loc, SourceType.ATS, base if ok else 0.0, "normalize", status, raw["location"])

        if raw.get("years_experience") is not None:
            pc.parsed_fields["years_experience"] = _fv(raw["years_experience"], SourceType.ATS, base)

        skills = raw.get("skills") or []
        skill_list = []
        for s in skills:
            canon, ok = canonicalize_skill(s)
            if ok:
                skill_list.append({"name": canon, "confidence": base, "sources": [source_id]})
        if skill_list:
            pc.parsed_fields["skills"] = _fv(skill_list, SourceType.ATS, base)

        experience = raw.get("experience") or []
        exp_list = []
        for e in experience:
            start, start_ok = normalize_date_to_month(e.get("start"))
            end, end_ok = normalize_date_to_month(e.get("end")) if e.get("end") else (None, True)
            exp_list.append(
                {
                    "company": e.get("company"),
                    "title": e.get("title"),
                    "start": start if start_ok else None,
                    "end": end if end_ok else None,
                    "summary": e.get("summary"),
                }
            )
        if exp_list:
            pc.parsed_fields["experience"] = _fv(exp_list, SourceType.ATS, base)

        education = raw.get("education") or []
        if education:
            pc.parsed_fields["education"] = _fv(education, SourceType.ATS, base)

        if raw.get("emails"):
            pc.parsed_fields["primary_email_raw"] = _fv(raw["emails"][0], SourceType.ATS, base)

    except Exception as exc:  # noqa: BLE001 - parsers must never crash the run
        logger.warning("ATS parse error for %s: %s", source_id, exc)
        pc.parsing_errors.append(f"unexpected parse error: {exc}")

    return pc


# ---------------------------------------------------------------------------
# Recruiter notes (unstructured free text)
# ---------------------------------------------------------------------------

EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_PATTERN = re.compile(r"\+?\d[\d\-\.\(\) ]{6,}\d")
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HEADLINE_PATTERN = re.compile(r"headline[^:]*:\s*\"?([^\"\n]+)\"?", re.IGNORECASE)
GITHUB_URL_PATTERN = re.compile(r"github\.com/([a-zA-Z0-9\-]+)", re.IGNORECASE)
GITHUB_LABEL_PATTERN = re.compile(r"github\s*[:\s]\s*([a-zA-Z0-9\-]+)(?!\.com)", re.IGNORECASE)
PORTFOLIO_PATTERN = re.compile(r"portfolio[:\s]+([a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}(?:/\S*)?)", re.IGNORECASE)


def _extract_github_username(text: str) -> str | None:
    m = GITHUB_URL_PATTERN.search(text)
    if m:
        return m.group(1)
    m = GITHUB_LABEL_PATTERN.search(text)
    if m and m.group(1).lower() != "com":
        return m.group(1)
    return None


def parse_recruiter_notes(text: str, source_id: str = "recruiter_notes") -> ParsedCandidate:
    """Parse free-text recruiter notes using regex/heuristic extraction."""
    pc = ParsedCandidate(source_type=SourceType.RECRUITER_NOTES, source_id=source_id, raw_data=text)
    base = BASE_CONFIDENCE[SourceType.RECRUITER_NOTES]

    if not text or not isinstance(text, str) or not text.strip():
        pc.parsing_errors.append("empty or non-text recruiter notes source")
        return pc

    try:
        lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
        if lines:
            # Heuristic: the first line is often "<Label> Notes — <Name>" or just the name.
            first_line = lines[0]
            name_match = re.search(r"[-\u2014]\s*([A-Z][a-zA-Z'.]+(?:\s+[A-Z][a-zA-Z'.]+)+)\s*$", first_line)
            if name_match:
                pc.parsed_fields["full_name"] = _fv(name_match.group(1).strip(), SourceType.RECRUITER_NOTES, base * 0.7, "heuristic")

        emails_found = []
        for m in EMAIL_PATTERN.finditer(text):
            norm, ok = normalize_email(m.group(0))
            if ok and norm not in emails_found:
                emails_found.append(norm)
        if emails_found:
            pc.parsed_fields["emails"] = _fv(emails_found, SourceType.RECRUITER_NOTES, base)

        phones_found = []
        for m in PHONE_PATTERN.finditer(text):
            candidate_str = m.group(0)
            if ISO_DATE_PATTERN.match(candidate_str.strip()):
                continue  # e.g. "2026-05-12" - a date, not a phone
            digit_count = sum(ch.isdigit() for ch in candidate_str)
            if digit_count < 9:
                continue  # too short to plausibly be a phone number
            norm, ok = normalize_phone(candidate_str)
            if ok and norm not in phones_found:
                phones_found.append(norm)
        if phones_found:
            pc.parsed_fields["phones"] = _fv(phones_found, SourceType.RECRUITER_NOTES, base)

        headline_match = HEADLINE_PATTERN.search(text)
        if headline_match:
            pc.parsed_fields["headline"] = _fv(headline_match.group(1).strip(), SourceType.RECRUITER_NOTES, base)

        github_username = _extract_github_username(text)
        portfolio_match = PORTFOLIO_PATTERN.search(text)
        if github_username or portfolio_match:
            links_value = {
                "linkedin": None,
                "github": f"github.com/{github_username}" if github_username else None,
                "portfolio": portfolio_match.group(1) if portfolio_match else None,
                "other": [],
            }
            pc.parsed_fields["links"] = _fv(links_value, SourceType.RECRUITER_NOTES, base)

        # Skill mentions: scan for any known alias as a whole word/phrase in the text.
        from src.normalizers import SKILL_ALIASES

        text_lower = text.lower()
        found_skills = []
        seen_canon = set()
        for alias, canon in SKILL_ALIASES.items():
            pattern = r"(?<![a-zA-Z])" + re.escape(alias) + r"(?![a-zA-Z])"
            if re.search(pattern, text_lower) and canon not in seen_canon:
                found_skills.append({"name": canon, "confidence": base, "sources": [source_id]})
                seen_canon.add(canon)
        if found_skills:
            pc.parsed_fields["skills"] = _fv(found_skills, SourceType.RECRUITER_NOTES, base)

        # Company / "since <date>" heuristic for experience.
        company_match = re.search(r"at\s+([A-Z][A-Za-z0-9&.,' ]+?)(?:\s+(?:in|since|as|,|\.|$))", text)
        since_match = re.search(r"since\s+([A-Za-z]+\s+\d{4})", text, re.IGNORECASE)
        if company_match:
            start, start_ok = (None, False)
            if since_match:
                start, start_ok = normalize_date_to_month(since_match.group(1))
            pc.parsed_fields["experience"] = _fv(
                [
                    {
                        "company": company_match.group(1).strip(),
                        "title": None,
                        "start": start if start_ok else None,
                        "end": None,
                        "summary": None,
                    }
                ],
                SourceType.RECRUITER_NOTES,
                base * 0.7,
                "heuristic",
            )

    except Exception as exc:  # noqa: BLE001
        logger.warning("Recruiter notes parse error for %s: %s", source_id, exc)
        pc.parsing_errors.append(f"unexpected parse error: {exc}")

    return pc
