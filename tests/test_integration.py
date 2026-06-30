import json
from pathlib import Path

import pytest

from src.config_processor import ConfigError
from src.transformer import CandidateTransformer

FIXTURES = Path(__file__).parent.parent / "sample_data" / "input"
CONFIGS = Path(__file__).parent.parent / "configs"


def _inputs():
    return json.loads((FIXTURES / "inputs.json").read_text())


def test_full_pipeline_default_config_produces_two_candidates():
    result = CandidateTransformer().transform(_inputs())
    assert len(result["candidates"]) == 2


def test_full_pipeline_merges_ats_and_notes_for_same_person():
    result = CandidateTransformer().transform(_inputs())
    names = {c["full_name"] for c in result["candidates"]}
    assert "Ananya Rao" in names
    assert "Rohan Mehta" in names  # stays separate, not wrongly merged


def test_full_pipeline_skills_combined_and_canonicalized():
    result = CandidateTransformer().transform(_inputs())
    ananya = next(c for c in result["candidates"] if c["full_name"] == "Ananya Rao")
    assert "Machine Learning" in ananya["skills"]  # "ml" from notes, canonicalized
    assert "Python" in ananya["skills"]


def test_full_pipeline_conflicting_phones_both_preserved():
    result = CandidateTransformer().transform(_inputs())
    ananya = next(c for c in result["candidates"] if c["full_name"] == "Ananya Rao")
    assert len(ananya["phones"]) == 2
    assert result["metadata"]["merge_report"]["conflicts_resolved"] >= 1


def test_full_pipeline_garbage_source_does_not_crash_run():
    result = CandidateTransformer().transform(_inputs())
    assert result["metadata"]["merge_report"]["sources_skipped"] == 1
    assert len(result["candidates"]) == 2  # the other sources still processed fine


def test_full_pipeline_with_custom_config():
    config = json.loads((CONFIGS / "custom_config.json").read_text())
    result = CandidateTransformer().transform(_inputs(), config)
    ananya = next(c for c in result["candidates"] if c["full_name"] == "Ananya Rao")
    assert "primary_email" in ananya
    assert "emails" not in ananya  # renamed away, original key shouldn't appear
    assert ananya["country"] == "IN"


def test_normalization_applied_end_to_end():
    result = CandidateTransformer().transform(_inputs())
    ananya = next(c for c in result["candidates"] if c["full_name"] == "Ananya Rao")
    assert all(p.startswith("+91") for p in ananya["phones"])
    assert ananya["location"]["country"] == "IN"
    for exp in ananya["experience"]:
        if exp["start"]:
            assert len(exp["start"]) == 7  # YYYY-MM


def test_required_missing_field_raises_config_error():
    from src.merger import merge_group
    from src.models import ParsedCandidate, SourceType
    from src.config_processor import project

    empty_candidate = ParsedCandidate(source_type=SourceType.ATS, source_id="empty", raw_data={})
    profile = merge_group([empty_candidate])
    config = {"fields": [{"path": "full_name", "type": "string", "required": True}]}
    with pytest.raises(ConfigError):
        project(profile, config)


def test_empty_input_returns_empty_result_not_error():
    result = CandidateTransformer().transform({"candidates": []})
    assert result["candidates"] == []
