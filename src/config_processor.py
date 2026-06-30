"""Projects a canonical CandidateProfile into whatever shape a runtime
config requests, without ever mutating the canonical record itself.
"""

from __future__ import annotations

import logging
import re

from src.models import CandidateProfile
from src.normalizers import canonicalize_skill, normalize_email, normalize_phone

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Raised when on_missing == 'error' and a required value is missing,
    or the config itself is structurally invalid."""


DEFAULT_CONFIG = {
    "fields": [
        {"path": "candidate_id", "type": "string", "required": True},
        {"path": "full_name", "type": "string"},
        {"path": "emails", "type": "string[]"},
        {"path": "phones", "type": "string[]"},
        {"path": "location", "type": "object"},
        {"path": "links", "type": "object"},
        {"path": "headline", "type": "string"},
        {"path": "years_experience", "type": "number"},
        {"path": "skills", "from": "skills[].name", "type": "string[]"},
        {"path": "experience", "type": "array"},
        {"path": "education", "type": "array"},
    ],
    "include_confidence": True,
    "include_provenance": True,
    "on_missing": "null",
}


def _resolve_path(profile: CandidateProfile, path: str):
    """Resolve a dotted/array path like 'skills[].name' or 'phones[0]'
    against the canonical profile. Returns (value, found, source_field)."""
    array_map = re.match(r"^([a-zA-Z_]+)\[\]\.(\w+)$", path)
    if array_map:
        field_name, subfield = array_map.groups()
        fv = profile.fields.get(field_name)
        if fv is None or fv.value is None:
            return None, False, field_name
        try:
            return [item.get(subfield) for item in fv.value], True, field_name
        except (AttributeError, TypeError):
            return None, False, field_name

    indexed = re.match(r"^([a-zA-Z_]+)\[(\d+)\]$", path)
    if indexed:
        field_name, idx = indexed.groups()
        fv = profile.fields.get(field_name)
        if fv is None or fv.value is None:
            return None, False, field_name
        try:
            return fv.value[int(idx)], True, field_name
        except (IndexError, TypeError):
            return None, False, field_name

    if path == "candidate_id":
        return profile.candidate_id, True, "candidate_id"

    dotted = path.split(".", 1)
    field_name = dotted[0]
    fv = profile.fields.get(field_name)
    if fv is None or fv.value is None:
        return None, False, field_name
    if len(dotted) == 2:
        try:
            return fv.value.get(dotted[1]), True, field_name
        except AttributeError:
            return None, False, field_name
    return fv.value, True, field_name


def _apply_normalize(value, normalize: str):
    if value is None or not normalize:
        return value
    if normalize.upper() == "E164":
        if isinstance(value, list):
            return [normalize_phone(v)[0] for v in value]
        return normalize_phone(value)[0]
    if normalize == "canonical":
        if isinstance(value, list):
            return [canonicalize_skill(v)[0] for v in value]
        return canonicalize_skill(value)[0]
    if normalize == "email":
        if isinstance(value, list):
            return [normalize_email(v)[0] for v in value]
        return normalize_email(value)[0]
    return value


def _coerce_type(value, expected_type: str):
    if value is None:
        return value
    if expected_type == "string" and not isinstance(value, str):
        return str(value)
    if expected_type == "number" and isinstance(value, str):
        try:
            return float(value) if "." in value else int(value)
        except ValueError:
            return value
    return value


def project(profile: CandidateProfile, config: dict | None) -> dict:
    """Apply a runtime config to produce the final output dict."""
    cfg = config or DEFAULT_CONFIG
    if "fields" not in cfg or not isinstance(cfg["fields"], list):
        raise ConfigError("config must contain a 'fields' list")

    global_on_missing = cfg.get("on_missing", "null")
    include_confidence = cfg.get("include_confidence", False)
    include_provenance = cfg.get("include_provenance", False)

    output: dict = {}
    used_source_fields: set[str] = set()
    for field_spec in cfg["fields"]:
        out_path = field_spec.get("path")
        if not out_path:
            raise ConfigError("each field entry needs a 'path'")
        source_path = field_spec.get("from", out_path)
        field_on_missing = field_spec.get("on_missing", global_on_missing)
        required = field_spec.get("required", False)

        value, found, source_field = _resolve_path(profile, source_path)

        if not found or value is None:
            if required or field_on_missing == "error":
                raise ConfigError(f"required field '{out_path}' (from '{source_path}') is missing")
            if field_on_missing == "omit":
                continue
            output[out_path] = None
            continue

        used_source_fields.add(source_field)
        value = _apply_normalize(value, field_spec.get("normalize"))
        value = _coerce_type(value, field_spec.get("type", "string"))
        output[out_path] = value

        if include_confidence and source_field in profile.fields:
            output.setdefault("_confidence", {})[out_path] = round(profile.fields[source_field].confidence, 3)

    if include_provenance:
        output["_provenance"] = [p for p in profile.provenance() if p["field"] in used_source_fields]
    if include_confidence:
        output["overall_confidence"] = profile.overall_confidence

    return output
