"""Core data models for the candidate transformer pipeline.

These represent the data as it flows through the system: a raw parsed
record from one source (ParsedCandidate), a single field's value plus
its metadata (FieldValue), and the merged canonical record for one
person (CandidateProfile).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class SourceType(Enum):
    """The kinds of input sources we know how to parse.

    The integer value doubles as a default priority ranking (lower
    number = generally more reliable / verified), used as a tiebreaker
    during merge when two sources report the same field with equal
    confidence.
    """

    RECRUITER_CSV = 1
    ATS = 2
    LINKEDIN = 3
    RECRUITER_NOTES = 4
    RESUME = 5
    GITHUB = 6
    OTHER = 7


class NormalizationStatus(Enum):
    """How well a value survived normalization."""

    VALID = "valid"
    PARTIAL = "partial"
    FAILED = "failed"


@dataclass
class FieldValue:
    """A single field's value, with where it came from and how sure we are."""

    value: Any
    source: SourceType
    confidence: float
    method: str = "direct"
    normalization_status: NormalizationStatus = NormalizationStatus.VALID
    original_value: Optional[Any] = None

    def to_dict(self) -> dict:
        return {
            "value": self.value,
            "source": self.source.name,
            "confidence": round(self.confidence, 3),
            "method": self.method,
            "normalization_status": self.normalization_status.value,
        }


@dataclass
class ParsedCandidate:
    """A single source's view of one candidate, before merging."""

    source_type: SourceType
    source_id: str
    raw_data: Any
    parsed_fields: dict[str, FieldValue] = field(default_factory=dict)
    parsing_errors: list[str] = field(default_factory=list)

    def get(self, name: str) -> Optional[Any]:
        fv = self.parsed_fields.get(name)
        return fv.value if fv else None


@dataclass
class CandidateProfile:
    """The merged, canonical record for one person."""

    candidate_id: str
    fields: dict[str, FieldValue] = field(default_factory=dict)
    conflicts: list[dict] = field(default_factory=list)
    matched_sources: list[str] = field(default_factory=list)
    overall_confidence: float = 0.0

    def get_field_value(self, name: str) -> Optional[Any]:
        fv = self.fields.get(name)
        return fv.value if fv else None

    def provenance(self) -> list[dict]:
        entries = [
            {"field": name, "source": fv.source.name, "method": fv.method}
            for name, fv in self.fields.items()
        ]
        entries.extend(
            {
                "field": c["field"],
                "source": c["losing_source"],
                "method": "conflict_recorded",
            }
            for c in self.conflicts
        )
        return entries
