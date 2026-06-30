# CandidateUnifier

Takes candidate data from multiple sources (an ATS export and free-text recruiter notes here)
and merges it into one canonical profile per person, with provenance and a confidence score
for every field. Built for the Eightfold Engineering Intern assignment.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

The pipeline itself only uses the Python standard library. `pytest` is the only dependency,
needed for the test suite.

## Running it

```bash
# Default output schema
python main.py --inputs sample_data/input/inputs.json --output output_default.json

# Custom output config (renamed/subset fields, see configs/custom_config.json)
python main.py --inputs sample_data/input/inputs.json --config configs/custom_config.json --output output_custom.json

# Print to stdout instead of writing a file
python main.py --inputs sample_data/input/inputs.json --print

# Verbose logging
python main.py --inputs sample_data/input/inputs.json --output output.json --log-level DEBUG
```

## Running tests

```bash
python -m pytest tests/ -v
```

40 tests covering normalizers, deduplication/matching, merge/conflict resolution, and full
end-to-end pipeline runs (including the malformed-source and missing-field edge cases).

## What's covered

- **Structured source:** ATS JSON export (`sample_data/input/ats_sample.json`)
- **Unstructured source:** recruiter notes free text (`sample_data/input/recruiter_notes_sample.txt`)
- Matching by exact email, exact phone, then fuzzy name similarity above a high threshold
- Conflict resolution with full provenance (losing values are recorded, not discarded)
- Per-field and overall confidence scoring
- A runtime config layer that can rename, subset, and re-normalize fields without touching
  the underlying pipeline (`configs/custom_config.json` is an example)
- Graceful handling of a missing/corrupted source file (`sample_data/input/garbage_sample.json`)
  without crashing the run

## Sample data

`sample_data/input/inputs.json` wires together four sources for the demo run:
- `ats_sample.json` and `recruiter_notes_sample.txt`: the same candidate, Ananya Rao, with a
  deliberate phone-number conflict between sources and a skill ("ml") that only appears in the
  notes, to make merge/confidence visible in the output.
- `ats_sample_2_unrelated.json`: a different candidate, to confirm the matcher doesn't
  over-merge unrelated people.
- `garbage_sample.json`: intentionally malformed JSON, to demonstrate graceful degradation.

## Assumptions and scope decisions

- Phone numbers with no country code default to +91 (India), since the sample data and the
  evaluator are India-based. This is configurable in `src/normalizers.py` if needed.
- Country name to ISO-3166 alpha-2 mapping is a small curated lookup, not an exhaustive gazetteer.
- The skill alias map is curated for common tech skills, not an exhaustive taxonomy.
- No live GitHub/LinkedIn API calls, OCR for scanned resumes, or UI beyond the CLI. These are
  explicitly out of scope, covered in more detail in the design doc.
- Matching uses email/phone first and a fuzzy-name fallback only above an 0.85 similarity
  threshold; below that, records are deliberately kept separate rather than risking a false merge.

## Project structure

```
candidate-unifier/
├── src/
│   ├── models.py            # SourceType, FieldValue, CandidateProfile, ParsedCandidate
│   ├── parsers.py           # ATS JSON + recruiter notes parsers
│   ├── normalizers.py       # phone, email, date, location, skill normalizers
│   ├── deduplicator.py      # match-key + fuzzy matching
│   ├── merger.py            # conflict resolution, provenance, confidence scoring
│   ├── config_processor.py  # runtime config -> projection layer
│   ├── validators.py        # output schema validation
│   ├── transformer.py       # orchestrates the full pipeline
│   └── utils.py             # shared helper functions
├── tests/
│   ├── test_normalizers.py
│   ├── test_deduplicator.py
│   ├── test_merger.py
│   └── test_integration.py
├── sample_data/input/       # sample fixtures, see above
├── configs/
│   └── custom_config.json
├── main.py                  # CLI entry point
├── requirements.txt
└── README.md
```
