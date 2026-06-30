"""Small stateless helper functions used by parsers and normalizers."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Optional


def fuzzy_match(a: Optional[str], b: Optional[str]) -> float:
    """Return a 0..1 similarity score between two strings.

    Returns 0.0 if either input is missing. Case-insensitive and
    whitespace-normalized before comparing.
    """
    if not a or not b:
        return 0.0
    a_norm = normalize_whitespace(a)
    b_norm = normalize_whitespace(b)
    return SequenceMatcher(None, a_norm, b_norm).ratio()


def normalize_whitespace(text: str) -> str:
    """Strip, collapse internal whitespace, and lowercase."""
    return re.sub(r"\s+", " ", text.strip()).lower()


def safe_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def safe_int(value: Any) -> Optional[int]:
    f = safe_float(value)
    return int(f) if f is not None else None


EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
PHONE_DIGITS_RE = re.compile(r"^\+?\d{7,15}$")


def is_valid_email(email: Optional[str]) -> bool:
    if not email:
        return False
    return bool(EMAIL_RE.match(email.strip()))


def is_valid_phone_digits(digits: str) -> bool:
    return bool(PHONE_DIGITS_RE.match(digits))


def split_location(location_str: Optional[str]) -> list[str]:
    if not location_str:
        return []
    return [p.strip() for p in location_str.split(",") if p.strip()]


def find_first(pattern: str, text: str, flags: int = re.IGNORECASE) -> Optional[str]:
    """Return the first regex group match in text, or None."""
    m = re.search(pattern, text, flags)
    if not m:
        return None
    return m.group(1) if m.groups() else m.group(0)
