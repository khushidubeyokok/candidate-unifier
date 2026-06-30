from src.merger import merge_group
from src.models import FieldValue, ParsedCandidate, SourceType


def _pc(source_id, source_type=SourceType.ATS, **fields):
    pc = ParsedCandidate(source_type=source_type, source_id=source_id, raw_data={})
    for name, (value, confidence) in fields.items():
        pc.parsed_fields[name] = FieldValue(value=value, source=source_type, confidence=confidence)
    return pc


def test_higher_confidence_scalar_wins():
    a = _pc("a", headline=("Engineer", 0.9))
    b = _pc("b", source_type=SourceType.RECRUITER_NOTES, headline=("Senior Engineer", 0.6))
    profile = merge_group([a, b])
    assert profile.get_field_value("headline") == "Engineer"


def test_conflict_is_recorded_not_discarded():
    a = _pc("a", phones=(["+919876543210"], 0.9))
    b = _pc(
        "b",
        source_type=SourceType.RECRUITER_NOTES,
        phones=(["+919876543299"], 0.6),
    )
    profile = merge_group([a, b])
    # arrays union rather than conflict, so both numbers should be present
    assert "+919876543210" in profile.get_field_value("phones")
    assert "+919876543299" in profile.get_field_value("phones")


def test_skills_union_and_dedupe():
    a = _pc("a", skills=([{"name": "Python", "confidence": 0.9, "sources": ["a"]}], 0.9))
    b = _pc(
        "b",
        source_type=SourceType.RECRUITER_NOTES,
        skills=([{"name": "Python", "confidence": 0.6, "sources": ["b"]}, {"name": "Go", "confidence": 0.6, "sources": ["b"]}], 0.6),
    )
    profile = merge_group([a, b])
    names = [s["name"] for s in profile.get_field_value("skills")]
    assert names.count("Python") == 1
    assert "Go" in names


def test_provenance_populated_for_every_field():
    a = _pc("a", full_name=("Jane Doe", 0.9))
    profile = merge_group([a])
    fields_in_provenance = {p["field"] for p in profile.provenance()}
    assert "full_name" in fields_in_provenance


def test_overall_confidence_is_between_zero_and_one():
    a = _pc("a", full_name=("Jane Doe", 0.9), emails=(["jane@example.com"], 0.9))
    profile = merge_group([a])
    assert 0.0 <= profile.overall_confidence <= 1.0
