from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

from src.vocabulary.han import han_chars, is_han
from src.vocabulary.profile import Profile
from src.vocabulary.segment import segment_words


def strip_protected(text: str, protected: Iterable[str]) -> str:
    out = text
    for term in sorted({t for t in protected if t}, key=len, reverse=True):
        out = out.replace(term, "")
    return out


def character_coverage(text: str, profile: Profile, extra_protected: Iterable[str] | None = None) -> dict[str, Any]:
    protected = set(profile.protected_terms)
    if extra_protected:
        protected.update(extra_protected)
    raw_chars = han_chars(text)
    stripped = strip_protected(text, protected)
    chars = han_chars(stripped)
    if profile.unrestricted:
        known = len(chars)
    else:
        known = sum(1 for ch in chars if ch in profile.known_characters)
    unknown = [ch for ch in chars if (not profile.unrestricted and ch not in profile.known_characters)]
    total = len(chars)
    return {
        "character_coverage": (known / total) if total else 1.0,
        "character_coverage_raw": (
            (sum(1 for ch in raw_chars if profile.unrestricted or ch in profile.known_characters or any(ch in t for t in protected)) / len(raw_chars))
            if raw_chars
            else 1.0
        ),
        "n_han": total,
        "n_han_raw": len(raw_chars),
        "unknown_characters": sorted(set(unknown)),
        "n_unknown_character_types": len(set(unknown)),
        "violations_before_protected_strip": [
            ch for ch in raw_chars if not profile.unrestricted and ch not in profile.known_characters
        ],
    }


def word_coverage(text: str, profile: Profile, extra_protected: Iterable[str] | None = None, method: str = "jieba") -> dict[str, Any]:
    protected = set(profile.protected_terms)
    if extra_protected:
        protected.update(extra_protected)
    stripped = strip_protected(text, protected)
    words = [w for w in segment_words(stripped, method=method) if any(is_han(ch) for ch in w)]
    if profile.unrestricted:
        known_flags = [True] * len(words)
    else:
        known_flags = [w in profile.known_words or w in profile.known_characters for w in words]
    n = len(words)
    known_n = sum(1 for flag in known_flags if flag)
    unknown = [w for w, flag in zip(words, known_flags) if not flag]
    unique = set(words)
    unique_known = {w for w in unique if profile.unrestricted or w in profile.known_words or w in profile.known_characters}
    # compositional unknown words: all chars known, word itself unknown
    compositional = [
        w
        for w in unknown
        if w not in profile.known_words and all(ch in profile.known_characters for ch in han_chars(w))
    ]
    return {
        "word_coverage": (known_n / n) if n else 1.0,
        "n_words": n,
        "unknown_words": unknown,
        "unique_word_coverage": (len(unique_known) / len(unique)) if unique else 1.0,
        "compositional_unknown_words": compositional,
        "segmenter": method,
        "word_counts": dict(Counter(words)),
    }


def unique_character_coverage(text: str, profile: Profile, extra_protected: Iterable[str] | None = None) -> float:
    info = character_coverage(text, profile, extra_protected)
    chars = set(han_chars(strip_protected(text, set(profile.protected_terms) | set(extra_protected or []))))
    if not chars:
        return 1.0
    if profile.unrestricted:
        return 1.0
    known = {ch for ch in chars if ch in profile.known_characters}
    return len(known) / len(chars)
