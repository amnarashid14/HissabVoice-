"""Shared utility helpers."""

import re
import unicodedata

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_name(value: str) -> str:
    """Normalize product names and aliases for deterministic case-insensitive matching.

    Preserves Urdu/Arabic Unicode characters while normalizing compatibility forms,
    trimming outer whitespace, collapsing internal spaces, and casefolding Latin text.
    """
    normalized = unicodedata.normalize("NFKC", value).strip()
    normalized = _WHITESPACE_RE.sub(" ", normalized)
    return normalized.casefold()
