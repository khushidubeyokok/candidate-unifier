"""Field-level normalizers.

Every normalize() function returns (value, was_valid). On failure it
returns (None, False) rather than guessing — per the project's core
rule, an honest null beats a wrong-but-confident value.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from src.utils import is_valid_email, is_valid_phone_digits, split_location

# ---------------------------------------------------------------------------
# Phone
# ---------------------------------------------------------------------------

DEFAULT_COUNTRY_CODE = "91"  # India, used when a phone has no country code


def normalize_phone(raw: Optional[str]) -> tuple[Optional[str], bool]:
    if not raw:
        return None, False
    digits = re.sub(r"[^\d+]", "", raw)
    had_plus = digits.startswith("+")
    digits = digits.lstrip("+")
    if not digits.isdigit():
        return None, False

    if had_plus:
        e164 = "+" + digits
    elif len(digits) == 10:
        # bare 10-digit local number -> assume default country code
        e164 = "+" + DEFAULT_COUNTRY_CODE + digits
    else:
        e164 = "+" + digits

    # E.164: + then 8-15 digits total (1-3 country code + subscriber number)
    if not re.match(r"^\+\d{8,15}$", e164):
        return None, False
    return e164, True


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------


def normalize_email(raw: Optional[str]) -> tuple[Optional[str], bool]:
    if not raw:
        return None, False
    cleaned = raw.strip().lower()
    if not is_valid_email(cleaned):
        return None, False
    return cleaned, True


# ---------------------------------------------------------------------------
# Date -> YYYY-MM
# ---------------------------------------------------------------------------

_DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%B %Y", "%b %Y", "%Y-%m", "%Y"]


def normalize_date_to_month(raw: Optional[str]) -> tuple[Optional[str], bool]:
    if not raw:
        return None, False
    raw = str(raw).strip()
    if raw.lower() in ("present", "current", "now", "ongoing"):
        return None, False  # caller should treat "present" specially, not as a date
    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        if dt.year < 1900 or dt.year > datetime.now().year + 10:
            return None, False
        return dt.strftime("%Y-%m"), True
    return None, False


# ---------------------------------------------------------------------------
# Location
# ---------------------------------------------------------------------------

# Small lookup of common country names/aliases -> ISO-3166 alpha-2.
# Not exhaustive by design (out of scope per the design doc); covers
# what's plausible in sample/test data.
COUNTRY_TO_ISO2 = {
    "india": "IN",
    "united states": "US",
    "united states of america": "US",
    "usa": "US",
    "us": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "canada": "CA",
    "germany": "DE",
    "australia": "AU",
    "singapore": "SG",
}

# States/regions that imply a country if the country itself is omitted.
REGION_IMPLIES_COUNTRY = {
    "karnataka": "IN",
    "maharashtra": "IN",
    "delhi": "IN",
    "tamil nadu": "IN",
    "telangana": "IN",
    "ca": "US",
    "california": "US",
    "ny": "US",
    "new york": "US",
    "texas": "US",
}


def normalize_location(raw: Optional[str]) -> tuple[Optional[dict], bool]:
    if not raw:
        return None, False
    parts = split_location(raw)
    if not parts:
        return None, False

    city = parts[0] if len(parts) >= 1 else None
    region = parts[1] if len(parts) >= 2 else None
    country_raw = parts[2] if len(parts) >= 3 else None

    country_iso2 = None
    if country_raw:
        country_iso2 = COUNTRY_TO_ISO2.get(country_raw.strip().lower())
    if not country_iso2 and region:
        country_iso2 = REGION_IMPLIES_COUNTRY.get(region.strip().lower())

    if not city:
        return None, False

    return {"city": city, "region": region, "country": country_iso2}, True


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------

SKILL_ALIASES = {
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "py": "Python",
    "python": "Python",
    "golang": "Go",
    "go": "Go",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "react native": "React Native",
    "reactjs": "React",
    "react": "React",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "ai": "Artificial Intelligence",
    "django": "Django",
    "flask": "Flask",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "sql": "SQL",
    "spark": "Apache Spark",
    "aws": "AWS",
    "gcp": "Google Cloud Platform",
    "azure": "Microsoft Azure",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "docker": "Docker",
    "c++": "C++",
    "cpp": "C++",
    "c#": "C#",
    "csharp": "C#",
    "java": "Java",
    "rust": "Rust",
    "ruby": "Ruby",
    "rails": "Ruby on Rails",
    "html": "HTML",
    "css": "CSS",
}


def canonicalize_skill(raw: Optional[str]) -> tuple[Optional[str], bool]:
    if not raw or not raw.strip():
        return None, False
    key = raw.strip().lower()
    if key in SKILL_ALIASES:
        return SKILL_ALIASES[key], True
    # Unknown skill: pass through with simple title-casing rather than
    # dropping it — we still know *something*, just not a canonical form.
    return raw.strip(), True
