from __future__ import annotations

from collections import Counter
from typing import Any


def repetition_rate(token_ids: list[int], n: int = 3) -> float:
    if len(token_ids) < n:
        return 0.0
    grams = [tuple(token_ids[i : i + n]) for i in range(len(token_ids) - n + 1)]
    counts = Counter(grams)
    repeated = sum(c - 1 for c in counts.values() if c > 1)
    return repeated / max(len(grams), 1)


def distinct_n(token_ids: list[int], n: int) -> float:
    if len(token_ids) < n:
        return 0.0
    grams = [tuple(token_ids[i : i + n]) for i in range(len(token_ids) - n + 1)]
    return len(set(grams)) / max(len(grams), 1)


def language_shares(steps: list[dict[str, Any]]) -> dict[str, float]:
    if not steps:
        return {"RU": 0.0, "ZH": 0.0, "EN": 0.0, "OTHER": 0.0}
    counts = Counter(step.get("selected_language", "OTHER") for step in steps)
    n = len(steps)
    return {key: counts.get(key, 0) / n for key in ("RU", "ZH", "EN", "NEUTRAL", "OTHER")}


def compliance(steps: list[dict[str, Any]]) -> float:
    relevant = [s for s in steps if s.get("required_language") in {"RU", "ZH", "EN"} and s.get("category") not in {"SPECIAL"}]
    if not relevant:
        return 1.0
    ok = 0
    for step in relevant:
        req = step["required_language"]
        cat = step.get("category")
        lang = step.get("selected_language")
        if lang == req or cat in {"NUM", "PUNCT", "SPACE", "SPECIAL"}:
            ok += 1
    return ok / len(relevant)


def summarize_steps(steps: list[dict[str, Any]], token_ids: list[int]) -> dict[str, Any]:
    if not steps:
        return {
            "n_tokens": 0,
            "mean_entropy_before": None,
            "mean_entropy_after": None,
            "mean_constraint_cost": None,
            "language_shares": language_shares(steps),
            "compliance": 1.0,
            "repetition_rate": 0.0,
            "distinct_1": 0.0,
            "distinct_2": 0.0,
            "distinct_3": 0.0,
        }
    return {
        "n_tokens": len(token_ids),
        "mean_entropy_before": sum(s["entropy_before"] for s in steps) / len(steps),
        "mean_entropy_after": sum(s["entropy_after"] for s in steps) / len(steps),
        "mean_constraint_cost": sum(s.get("constraint_cost") or 0.0 for s in steps) / len(steps),
        "language_shares": language_shares(steps),
        "compliance": compliance(steps),
        "repetition_rate": repetition_rate(token_ids),
        "distinct_1": distinct_n(token_ids, 1),
        "distinct_2": distinct_n(token_ids, 2),
        "distinct_3": distinct_n(token_ids, 3),
        "spontaneous_switches": _spontaneous_switches(steps),
    }


def _spontaneous_switches(steps: list[dict[str, Any]]) -> int:
    langs = [s.get("selected_language") for s in steps if s.get("selected_language") in {"RU", "ZH", "EN"}]
    return sum(1 for a, b in zip(langs, langs[1:]) if a != b)
