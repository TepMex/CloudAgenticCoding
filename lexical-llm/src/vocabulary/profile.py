from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.paths import PERSONAL_DIR, PROFILES
from src.vocabulary.han import han_chars, nfkc, strip_html


@dataclass
class Profile:
    profile_id: str
    known_characters: set[str]
    known_words: set[str]
    protected_terms: set[str] = field(default_factory=set)
    word_familiarity: dict[str, float] = field(default_factory=dict)
    unrestricted: bool = False
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.profile_id,
            "known_characters": sorted(self.known_characters),
            "known_words": sorted(self.known_words),
            "protected_terms": sorted(self.protected_terms),
            "word_familiarity": self.word_familiarity,
            "unrestricted": self.unrestricted,
            "source": self.source,
        }

    def with_protected(self, extra: list[str] | set[str]) -> "Profile":
        merged = set(self.protected_terms)
        for term in extra:
            term = nfkc(strip_html(str(term))).strip()
            if term:
                merged.add(term)
        return Profile(
            profile_id=self.profile_id,
            known_characters=set(self.known_characters),
            known_words=set(self.known_words),
            protected_terms=merged,
            word_familiarity=dict(self.word_familiarity),
            unrestricted=self.unrestricted,
            source=self.source,
        )


def _as_set(values: Any) -> set[str]:
    out: set[str] = set()
    if not values:
        return out
    for item in values:
        text = nfkc(strip_html(str(item))).strip()
        if text:
            out.add(text)
    return out


def profile_from_mapping(profile_id: str, data: dict[str, Any], source: str = "") -> Profile:
    if data.get("unrestricted"):
        return Profile(
            profile_id=profile_id,
            known_characters=set(),
            known_words=set(),
            protected_terms=_as_set(data.get("protected_terms")),
            word_familiarity={},
            unrestricted=True,
            source=source,
        )
    chars = _as_set(data.get("known_characters"))
    words = _as_set(data.get("known_words"))
    if not chars:
        for word in words:
            chars.update(han_chars(word))
    familiarity = {}
    raw_fam = data.get("word_familiarity") or {}
    if isinstance(raw_fam, dict):
        for key, value in raw_fam.items():
            try:
                familiarity[nfkc(str(key))] = float(value)
            except (TypeError, ValueError):
                continue
    return Profile(
        profile_id=profile_id,
        known_characters=chars,
        known_words=words,
        protected_terms=_as_set(data.get("protected_terms")),
        word_familiarity=familiarity,
        unrestricted=False,
        source=source,
    )


def load_profile(profile_id: str, extra_protected: list[str] | None = None) -> Profile:
    pid = profile_id.upper() if profile_id.upper().startswith("V") else profile_id
    candidates = [
        PROFILES / f"{pid}.json",
        PROFILES / f"{profile_id}.json",
        PERSONAL_DIR / f"{profile_id}.json",
        Path(profile_id),
    ]
    path = next((p for p in candidates if p.exists() and p.is_file()), None)
    if path is None:
        raise FileNotFoundError(f"profile not found: {profile_id}")
    data = json.loads(path.read_text(encoding="utf-8"))
    profile = profile_from_mapping(pid if pid != "VALL" else "VALL", data, source=str(path))
    if extra_protected:
        profile = profile.with_protected(extra_protected)
    return profile


def list_profiles() -> list[str]:
    ids = sorted(p.stem for p in PROFILES.glob("V*.json"))
    personal = PERSONAL_DIR / "PERSONAL.json"
    if personal.exists():
        ids.append("PERSONAL")
    return ids
