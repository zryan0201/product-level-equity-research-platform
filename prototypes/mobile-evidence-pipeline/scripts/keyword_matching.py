"""Shared phrase matching for extraction and comparison rules."""

import re
from functools import lru_cache


@lru_cache(maxsize=1024)
def _keyword_pattern(keyword: str) -> re.Pattern:
    phrase = r"\s+".join(re.escape(word) for word in keyword.split())
    return re.compile(rf"(?<!\w){phrase}(?!\w)", re.IGNORECASE)


def keyword_matches(text: str, keyword: str) -> bool:
    """Match a phrase without interpreting embedded substrings as evidence."""
    normalized = " ".join(keyword.split()).casefold()
    return bool(normalized and _keyword_pattern(normalized).search(text))
