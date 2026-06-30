"""Merges a group of matched ParsedCandidate records into one
CandidateProfile, resolving conflicts and computing confidence.
"""

from __future__ import annotations

import hashlib
import logging

from src.models import CandidateProfile, FieldValue, ParsedCandidate, SourceType
from src.parsers import BASE_CONFIDENCE

logger = logging.getLogger(__name__)

# Fields where structured sources (CSV/ATS) should win ties — these are
# the fields a recruiter typically verifies at intake.
STRUCTURED_PRIORITY_FIELDS = {"emails", "phones", "current_company", "headline", "location"}

# Fields where less-structured sources (notes/resume/LinkedIn) should
# win ties — they usually carry richer narrative detail.
UNSTRUCTURED_PRIORITY_FIELDS = {"skills", "experience"}

ARRAY_FIELDS = {"emails", "phones", "skills", "experience", "education"}

STRUCTURED_SOURCES = {SourceType.RECRUITER_CSV, SourceType.ATS}


def _source_priority_rank(source: SourceType, field_name: str) -> int:
    """Lower rank = wins ties. Depends on whether the field favors
    structured or unstructured sources."""
    is_structured = source in STRUCTURED_SOURCES
    if field_name in STRUCTURED_PRIORITY_FIELDS:
        return 0 if is_structured else 1
    if field_name in UNSTRUCTURED_PRIORITY_FIELDS:
        return 0 if not is_structured else 1
    return source.value  # fall back to the enum's inherent ranking


def _candidate_id_for(group: list[ParsedCandidate]) -> str:
    key_parts = []
    for c in group:
        emails = c.get("emails") or []
        if emails:
            key_parts.append(emails[0])
    if not key_parts:
        for c in group:
            if c.get("full_name"):
                key_parts.append(c.get("full_name"))
                break
    if not key_parts:
        key_parts = [c.source_id for c in group]
    digest = hashlib.sha1("|".join(sorted(key_parts)).encode()).hexdigest()[:12]
    return f"cand_{digest}"


def merge_group(group: list[ParsedCandidate]) -> CandidateProfile:
    profile = CandidateProfile(candidate_id=_candidate_id_for(group))
    profile.matched_sources = [c.source_id for c in group]

    # Union of every field name seen across the group.
    all_field_names = set()
    for c in group:
        all_field_names.update(c.parsed_fields.keys())
    all_field_names = {f for f in all_field_names if not f.endswith("_raw")}

    for field_name in all_field_names:
        candidates_with_field = [
            (c, c.parsed_fields[field_name]) for c in group if field_name in c.parsed_fields and c.parsed_fields[field_name].value
        ]
        if not candidates_with_field:
            continue

        if field_name in ARRAY_FIELDS:
            merged_value, sources_used = _merge_array_field(field_name, candidates_with_field)
            best_conf = max(fv.confidence for _, fv in candidates_with_field)
            profile.fields[field_name] = FieldValue(
                value=merged_value,
                source=candidates_with_field[0][1].source,
                confidence=best_conf,
                method="union_dedup",
            )
        else:
            winner_c, winner_fv = _pick_winner(field_name, candidates_with_field)
            profile.fields[field_name] = FieldValue(
                value=winner_fv.value,
                source=winner_fv.source,
                confidence=winner_fv.confidence,
                method=winner_fv.method,
                normalization_status=winner_fv.normalization_status,
            )
            # Record losers as conflicts if they disagree with the winner.
            for c, fv in candidates_with_field:
                if fv is winner_fv:
                    continue
                if fv.value != winner_fv.value:
                    profile.conflicts.append(
                        {
                            "field": field_name,
                            "winning_value": winner_fv.value,
                            "losing_value": fv.value,
                            "losing_source": fv.source.name,
                            "losing_confidence": round(fv.confidence, 3),
                        }
                    )

    profile.overall_confidence = _compute_overall_confidence(profile)
    return profile


def _pick_winner(field_name: str, candidates_with_field):
    def sort_key(item):
        _, fv = item
        return (-fv.confidence, _source_priority_rank(fv.source, field_name))

    return sorted(candidates_with_field, key=sort_key)[0]


def _merge_array_field(field_name: str, candidates_with_field):
    sources_used = []
    if field_name == "skills":
        merged: dict[str, dict] = {}
        for c, fv in candidates_with_field:
            for skill in fv.value:
                name = skill["name"]
                if name not in merged or skill["confidence"] > merged[name]["confidence"]:
                    merged[name] = skill
                else:
                    merged[name]["sources"] = list(set(merged[name]["sources"] + skill["sources"]))
            sources_used.append(fv.source.name)
        return list(merged.values()), sources_used

    if field_name in ("experience", "education"):
        key_field = "company" if field_name == "experience" else "institution"
        merged_by_key: dict[str, dict] = {}
        order: list[str] = []
        for c, fv in candidates_with_field:
            for item in fv.value:
                raw_key = (item.get(key_field) or "").strip().lower()
                if not raw_key:
                    continue
                if raw_key not in merged_by_key:
                    merged_by_key[raw_key] = dict(item)
                    order.append(raw_key)
                else:
                    # Fill in any fields the existing entry is missing,
                    # rather than keeping two near-duplicate entries.
                    existing = merged_by_key[raw_key]
                    for k, v in item.items():
                        if v and not existing.get(k):
                            existing[k] = v
            sources_used.append(fv.source.name)
        return [merged_by_key[k] for k in order], sources_used

    # emails / phones: simple union, preserve order, dedupe
    merged = []
    for c, fv in candidates_with_field:
        for v in fv.value:
            if v not in merged:
                merged.append(v)
        sources_used.append(fv.source.name)
    return merged, sources_used


REQUIRED_FOR_COMPLETENESS = ["full_name", "emails", "phones", "location", "headline", "skills", "experience"]


def _compute_overall_confidence(profile: CandidateProfile) -> float:
    if not profile.fields:
        return 0.0
    populated = [profile.fields[f] for f in REQUIRED_FOR_COMPLETENESS if f in profile.fields]
    if not populated:
        return round(sum(fv.confidence for fv in profile.fields.values()) / len(profile.fields), 3)
    completeness = len(populated) / len(REQUIRED_FOR_COMPLETENESS)
    avg_confidence = sum(fv.confidence for fv in populated) / len(populated)
    return round(avg_confidence * (0.5 + 0.5 * completeness), 3)
