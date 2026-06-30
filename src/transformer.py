"""CandidateTransformer: orchestrates the full pipeline end to end."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from src.config_processor import DEFAULT_CONFIG, ConfigError, project
from src.deduplicator import find_matches
from src.merger import merge_group
from src.models import ParsedCandidate, SourceType
from src.parsers import parse_ats_json, parse_recruiter_notes
from src.validators import validate

logger = logging.getLogger(__name__)

PARSERS = {
    "ats": ("json", parse_ats_json),
    "recruiter_csv": ("json", parse_ats_json),  # CSV rows are pre-converted to dicts upstream
    "recruiter_notes": ("text", parse_recruiter_notes),
}


class CandidateTransformer:
    """Runs ingest -> parse -> normalize -> match -> merge -> project -> validate -> emit."""

    def transform(self, inputs: dict, config: dict | None = None) -> dict:
        log: list[str] = []
        parsed: list[ParsedCandidate] = []
        skipped = 0

        candidate_specs = inputs.get("candidates", [])
        for spec in candidate_specs:
            source_type = spec.get("source_type")
            handler = PARSERS.get(source_type)
            if handler is None:
                log.append(f"unknown source_type '{source_type}', skipped")
                skipped += 1
                continue
            kind, parser_fn = handler

            raw = self._load_raw(spec, kind, log)
            if raw is None:
                skipped += 1
                continue

            try:
                pc = parser_fn(raw, source_id=spec.get("path", source_type))
                if pc.parsing_errors:
                    log.append(f"{spec.get('path', source_type)}: {'; '.join(pc.parsing_errors)}")
                parsed.append(pc)
                log.append(f"parsed {spec.get('path', source_type)} as {source_type}")
            except Exception as exc:  # noqa: BLE001 - never let one bad source kill the run
                logger.warning("Failed to parse %s: %s", spec, exc)
                log.append(f"failed to parse {spec.get('path', source_type)}: {exc}")
                skipped += 1

        groups = find_matches(parsed)
        log.append(f"grouped {len(parsed)} parsed source(s) into {len(groups)} candidate(s)")

        profiles = [merge_group([parsed[i] for i in group]) for group in groups]

        conflicts_total = sum(len(p.conflicts) for p in profiles)

        cfg = config or DEFAULT_CONFIG
        results = []
        validation_errors_all = []
        for profile in profiles:
            try:
                projected = project(profile, cfg)
            except ConfigError as exc:
                log.append(f"config error for candidate {profile.candidate_id}: {exc}")
                validation_errors_all.append(str(exc))
                continue
            ok, errors = validate(projected, cfg)
            if not ok:
                validation_errors_all.extend(errors)
                log.append(f"validation errors for {profile.candidate_id}: {errors}")
            results.append(projected)

        return {
            "candidates": results,
            "metadata": {
                "processing_log": log,
                "merge_report": {
                    "sources_processed": len(parsed),
                    "sources_skipped": skipped,
                    "candidates_after_merge": len(profiles),
                    "conflicts_resolved": conflicts_total,
                },
                "validation_errors": validation_errors_all,
            },
        }

    @staticmethod
    def _load_raw(spec: dict, kind: str, log: list[str]):
        path = spec.get("path")
        data = spec.get("data")
        try:
            if data is not None:
                return data
            if path is None:
                log.append("source spec missing both 'path' and 'data', skipped")
                return None
            text = Path(path).read_text(encoding="utf-8")
            if kind == "json":
                return json.loads(text)
            return text
        except FileNotFoundError:
            log.append(f"source file not found: {path}, skipped")
            return None
        except json.JSONDecodeError as exc:
            log.append(f"malformed JSON in {path}: {exc}, skipped")
            return None
        except Exception as exc:  # noqa: BLE001
            log.append(f"could not read {path}: {exc}, skipped")
            return None
