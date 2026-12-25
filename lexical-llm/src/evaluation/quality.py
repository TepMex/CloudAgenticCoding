from __future__ import annotations

import math
from collections import Counter
from typing import Any

from src.vocabulary.han import han_chars


def ngram_repetition(text: str, n: int = 3) -> float:
    chars = han_chars(text)
    if len(chars) < n:
        return 0.0
    grams = [tuple(chars[i : i + n]) for i in range(len(chars) - n + 1)]
    counts = Counter(grams)
    repeated = sum(c - 1 for c in counts.values() if c > 1)
    return repeated / max(len(grams), 1)


def copied_ratio(source: str, output: str) -> float:
    if not output:
        return 0.0
    src = "".join(han_chars(source))
    out = "".join(han_chars(output))
    if not out:
        return 0.0
    # longest common substring ratio approximation via containment of source sentences
    if out == src:
        return 1.0
    hit = sum(1 for ch in out if ch in set(src))
    return hit / len(out)


def sentence_stats(text: str) -> dict[str, Any]:
    parts = [p for p in __import__("re").split(r"[。！？!?]+", text) if p.strip()]
    lengths = [len(han_chars(p)) for p in parts]
    return {
        "n_sentences": len(parts),
        "mean_sentence_length": (sum(lengths) / len(lengths)) if lengths else 0.0,
    }


def automatic_quality(source: str, output: str, stopped_reason: str) -> dict[str, Any]:
    empty = not output.strip()
    incomplete = stopped_reason not in {"eos", "copy"} and not output.endswith(("。", "！", "？", "”", "’"))
    sstats = sentence_stats(output)
    length_ratio = (len(han_chars(output)) / max(len(han_chars(source)), 1)) if source else 0.0
    degraded = empty or ngram_repetition(output) > 0.35 or length_ratio > 3.0 or length_ratio < 0.3
    # Automatic 1-5 proxies, clearly not human scores.
    grammar = 1.0 if empty else (3.0 if incomplete else 4.0)
    naturalness = 1.0 if empty else max(1.0, 4.5 - 4.0 * ngram_repetition(output))
    return {
        "empty": empty,
        "incomplete": incomplete and not empty,
        "premature_eos": stopped_reason == "eos" and len(han_chars(output)) < max(4, int(0.3 * len(han_chars(source)))),
        "length_ratio": length_ratio,
        "copied_ratio": copied_ratio(source, output),
        "repetition_3": ngram_repetition(output, 3),
        "degraded": degraded,
        "automatic_grammar": grammar,
        "automatic_naturalness": naturalness,
        "human_grammar": None,
        "human_naturalness": None,
        "human_coherence": None,
        "human_clarity": None,
        "human_literary": None,
        **sstats,
    }
