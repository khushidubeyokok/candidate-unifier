"""Validates a projected output dict against the config that produced it."""

from __future__ import annotations


_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "string[]": lambda v: isinstance(v, list) and all(isinstance(x, str) or x is None for x in v),
}


def validate(output: dict, config: dict) -> tuple[bool, list[str]]:
    errors: list[str] = []
    fields = config.get("fields", [])

    for field_spec in fields:
        path = field_spec["path"]
        required = field_spec.get("required", False)
        expected_type = field_spec.get("type")

        if path not in output:
            if required:
                errors.append(f"required field '{path}' is missing from output")
            continue

        value = output[path]
        if value is None:
            continue  # nulls are always acceptable

        checker = _TYPE_CHECKS.get(expected_type)
        if checker and not checker(value):
            errors.append(f"field '{path}' expected type '{expected_type}', got {type(value).__name__}")

    return len(errors) == 0, errors
