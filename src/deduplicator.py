"""Decides which ParsedCandidate records refer to the same person.

Match priority: exact normalized email, then exact normalized phone,
then fuzzy name similarity above a high threshold. Below threshold,
records are kept separate — an uncertain merge is worse than two
separate provisional profiles.
"""

from __future__ import annotations

from src.models import ParsedCandidate
from src.utils import fuzzy_match

NAME_MATCH_THRESHOLD = 0.85


def _emails_of(c: ParsedCandidate) -> set[str]:
    return set(c.get("emails") or [])


def _phones_of(c: ParsedCandidate) -> set[str]:
    return set(c.get("phones") or [])


def _are_match(a: ParsedCandidate, b: ParsedCandidate) -> tuple[bool, str]:
    a_emails, b_emails = _emails_of(a), _emails_of(b)
    if a_emails and b_emails and a_emails & b_emails:
        return True, "exact_email"

    a_phones, b_phones = _phones_of(a), _phones_of(b)
    if a_phones and b_phones and a_phones & b_phones:
        return True, "exact_phone"

    name_a, name_b = a.get("full_name"), b.get("full_name")
    if name_a and name_b:
        score = fuzzy_match(name_a, name_b)
        if score >= NAME_MATCH_THRESHOLD:
            return True, f"fuzzy_name:{score:.2f}"

    return False, ""


def find_matches(candidates: list[ParsedCandidate]) -> list[list[int]]:
    """Group candidate indices that refer to the same person.

    Uses union-find so matches are transitive: if A matches B and B
    matches C, all three end up in one group even if A and C alone
    wouldn't have matched directly.
    """
    n = len(candidates)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    match_reasons: dict[tuple[int, int], str] = {}
    for i in range(n):
        for j in range(i + 1, n):
            matched, reason = _are_match(candidates[i], candidates[j])
            if matched:
                union(i, j)
                match_reasons[(i, j)] = reason

    groups: dict[int, list[int]] = {}
    for i in range(n):
        root = find(i)
        groups.setdefault(root, []).append(i)

    return list(groups.values())
