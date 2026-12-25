from __future__ import annotations

import math
import random
from typing import Sequence


def mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def bootstrap_ci(values: Sequence[float], n_boot: int = 1000, alpha: float = 0.05, seed: int = 0) -> dict[str, float]:
    if not values:
        return {"mean": float("nan"), "low": float("nan"), "high": float("nan"), "n": 0}
    rng = random.Random(seed)
    n = len(values)
    stats = []
    for _ in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        stats.append(mean(sample))
    stats.sort()
    lo = stats[int((alpha / 2) * n_boot)]
    hi = stats[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]
    return {"mean": mean(values), "low": lo, "high": hi, "n": n}


def paired_bootstrap_diff(a: Sequence[float], b: Sequence[float], n_boot: int = 1000, seed: int = 0) -> dict[str, float]:
    if len(a) != len(b) or not a:
        return {"mean": float("nan"), "low": float("nan"), "high": float("nan"), "n": 0}
    diffs = [x - y for x, y in zip(a, b)]
    out = bootstrap_ci(diffs, n_boot=n_boot, seed=seed)
    out["mean"] = mean(diffs)
    return out


def mcnemar_p(a_correct: Sequence[bool], b_correct: Sequence[bool]) -> float:
    n01 = n10 = 0
    for x, y in zip(a_correct, b_correct):
        if x and not y:
            n10 += 1
        elif y and not x:
            n01 += 1
    n = n01 + n10
    if n == 0:
        return 1.0
    # Exact binomial two-sided test.
    k = min(n01, n10)
    p = 0.0
    for i in range(k + 1):
        p += math.comb(n, i) * (0.5**n)
    return min(1.0, 2 * p)


def holm_correct(p_values: list[float]) -> list[float]:
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        value = min(1.0, (m - rank) * p_values[idx])
        running = max(running, value)
        adjusted[idx] = running
    return adjusted
