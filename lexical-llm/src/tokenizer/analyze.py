from __future__ import annotations

import json
from collections import Counter
from typing import Any

from src.paths import PROFILES, TOKENIZER_DIR, ensure_dirs
from src.tokenizer.catalog import build_catalog
from src.tokenizer.classify import CATEGORIES, classify_vocab
from src.vocabulary.coverage import word_coverage
from src.vocabulary.han import han_chars
from src.vocabulary.profile import load_profile, list_profiles
from src.vocabulary.segment import segment_words


CACHE_VERSION = 1


def analyze_tokenizer(tokenizer, model_id: str, reuse: bool = True) -> dict[str, Any]:
    ensure_dirs()
    stats_path = TOKENIZER_DIR / "stats.json"
    records_path = TOKENIZER_DIR / "records.jsonl"
    if reuse and stats_path.exists() and records_path.exists():
        stats = json.loads(stats_path.read_text(encoding="utf-8"))
        if stats.get("cache_version") == CACHE_VERSION and stats.get("model_id") == model_id:
            return {"stats": stats, "cached": True}

    records = classify_vocab(tokenizer)
    counts = Counter(rec.category for rec in records)
    length_hist = Counter(rec.n_han for rec in records if rec.n_han)
    representable = {}
    # Which Han chars appear in at least one complete token.
    seen_chars: set[str] = set()
    for rec in records:
        if rec.incomplete_utf8:
            continue
        seen_chars.update(han_chars(rec.decoded))

    profile_stats = {}
    for pid in list_profiles():
        profile = load_profile(pid)
        catalog, guard = build_catalog(tokenizer, profile)
        mask = catalog.empty_hard_mask(guard, profile)
        allowed_n = int(mask.sum().item())
        missing = sorted(ch for ch in profile.known_characters if ch not in seen_chars) if not profile.unrestricted else []
        # Unknown words composed of known characters: take frequent jieba cuts of concatenated known chars is too heavy.
        # Instead scan known_words is empty of unknowns by construction; compute from a small probe of two-char combos is huge.
        # Count words in the profile frequency lists is already known words. Probe: unique 2-char concatenations of a sample is not needed.
        # Use known characters to estimate compositional unknowns among jieba words from a built-in sample of profile words' neighbors:
        compositional = 0
        # Practical estimate: among 2-character strings formed by known chars that appear as tokenizer tokens.
        token_words = set()
        for rec in records:
            text = rec.decoded.strip()
            hans = han_chars(text)
            if hans and "".join(hans) == text and 1 < len(text) <= 4:
                token_words.add(text)
        if not profile.unrestricted:
            for word in token_words:
                if word not in profile.known_words and all(ch in profile.known_characters for ch in word):
                    compositional += 1
        profile_stats[pid] = {
            "n_tokens": len(records),
            "n_allowed_hard": allowed_n if not profile.unrestricted else len(records),
            "allowed_fraction": (allowed_n / len(records)) if records and not profile.unrestricted else 1.0,
            "missing_known_characters": missing[:50],
            "n_missing_known_characters": len(missing),
            "unknown_words_from_known_characters": compositional,
            "n_known_characters": len(profile.known_characters),
            "n_known_words": len(profile.known_words),
        }
        mask_path = TOKENIZER_DIR / f"mask_{pid}.pt"
        try:
            import torch

            torch.save(mask.cpu(), mask_path)
        except Exception:
            pass

    stats = {
        "cache_version": CACHE_VERSION,
        "model_id": model_id,
        "n_tokens": len(records),
        "categories": {name: int(counts.get(name, 0)) for name in CATEGORIES},
        "han_length_hist": {str(k): int(v) for k, v in sorted(length_hist.items())},
        "n_incomplete_utf8": int(counts.get("UTF8_INCOMPLETE", 0)),
        "n_representable_han": len(seen_chars),
        "profiles": profile_stats,
        "notes": [
            "Token content is recovered from byte-level BPE pieces, not from independent decode alone.",
            "Hard-mask allowed counts use the UTF-8 guard with empty pending state.",
        ],
    }
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    with records_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
    return {"stats": stats, "cached": False}
