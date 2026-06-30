from src.deduplicator import find_matches
from src.models import FieldValue, NormalizationStatus, ParsedCandidate, SourceType


def _pc(source_id, **fields):
    pc = ParsedCandidate(source_type=SourceType.ATS, source_id=source_id, raw_data={})
    for name, value in fields.items():
        pc.parsed_fields[name] = FieldValue(
            value=value, source=SourceType.ATS, confidence=0.9,
            normalization_status=NormalizationStatus.VALID,
        )
    return pc


def test_exact_email_match_groups_two_records():
    a = _pc("a", emails=["x@example.com"], full_name="X One")
    b = _pc("b", emails=["x@example.com"], full_name="Totally Different Name")
    groups = find_matches([a, b])
    assert len(groups) == 1
    assert set(groups[0]) == {0, 1}


def test_exact_phone_match_groups_two_records():
    a = _pc("a", phones=["+919876543210"])
    b = _pc("b", phones=["+919876543210"])
    groups = find_matches([a, b])
    assert len(groups) == 1


def test_fuzzy_name_match_above_threshold():
    a = _pc("a", full_name="Ananya Rao")
    b = _pc("b", full_name="Ananya Rao")  # identical -> definitely matches
    groups = find_matches([a, b])
    assert len(groups) == 1


def test_no_shared_key_stays_separate():
    a = _pc("a", emails=["a@example.com"], full_name="Alice Smith")
    b = _pc("b", emails=["b@example.com"], full_name="Bob Jones")
    groups = find_matches([a, b])
    assert len(groups) == 2


def test_unrelated_candidates_not_merged():
    a = _pc("a", emails=["ananya.rao@example.com"], full_name="Ananya Rao")
    b = _pc("b", emails=["rohan.mehta@example.com"], full_name="Rohan Mehta")
    groups = find_matches([a, b])
    assert len(groups) == 2
