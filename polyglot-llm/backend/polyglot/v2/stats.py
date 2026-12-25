from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Any, Sequence


def mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return float("nan")
    idx = min(len(sorted_vals) - 1, max(0, int(round(q * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def cluster_bootstrap_ci(
    values: Sequence[float],
    groups: Sequence[str],
    *,
    n_boot: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> dict[str, Any]:
    if not values or len(values) != len(groups):
        return {"mean": float("nan"), "low": float("nan"), "high": float("nan"), "n": 0, "n_clusters": 0}
    buckets: dict[str, list[float]] = defaultdict(list)
    for value, group in zip(values, groups):
        buckets[str(group)].append(float(value))
    keys = list(buckets)
    rng = random.Random(seed)
    stats = []
    for _ in range(n_boot):
        sample: list[float] = []
        for _k in keys:
            chosen = keys[rng.randrange(len(keys))]
            sample.extend(buckets[chosen])
        stats.append(mean(sample))
    stats.sort()
    return {
        "mean": mean(values),
        "low": _percentile(stats, alpha / 2),
        "high": _percentile(stats, 1 - alpha / 2),
        "n": len(values),
        "n_clusters": len(keys),
        "method": "cluster_bootstrap",
    }


def paired_cluster_diff(
    a: Sequence[float],
    b: Sequence[float],
    groups: Sequence[str],
    **kwargs: Any,
) -> dict[str, Any]:
    if not (len(a) == len(b) == len(groups)) or not a:
        return {"mean": float("nan"), "low": float("nan"), "high": float("nan"), "n": 0, "n_clusters": 0}
    diffs = [x - y for x, y in zip(a, b)]
    out = cluster_bootstrap_ci(diffs, groups, **kwargs)
    out["absolute_effect"] = out["mean"]
    denom = mean(b)
    out["relative_effect"] = (out["mean"] / denom) if denom not in {0.0, float("nan")} else None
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


def permutation_paired_p(
    a: Sequence[float],
    b: Sequence[float],
    *,
    n_perm: int = 2000,
    seed: int = 0,
    alternative: str = "greater",
) -> dict[str, Any]:
    if len(a) != len(b) or not a:
        return {"p": float("nan"), "n": 0, "observed": float("nan")}
    diffs = [x - y for x, y in zip(a, b)]
    observed = mean(diffs)
    rng = random.Random(seed)
    extreme = 0
    for _ in range(n_perm):
        flipped = [d if rng.random() < 0.5 else -d for d in diffs]
        stat = mean(flipped)
        if alternative == "greater" and stat >= observed:
            extreme += 1
        elif alternative == "less" and stat <= observed:
            extreme += 1
        elif alternative == "two-sided" and abs(stat) >= abs(observed):
            extreme += 1
    p = (extreme + 1) / (n_perm + 1)
    return {"p": p, "n": len(diffs), "observed": observed, "n_perm": n_perm, "alternative": alternative}


def power_two_proportions(p1: float, p2: float, n: int, alpha: float = 0.05) -> dict[str, Any]:
    """Normal approximation for a two-sided difference of independent proportions."""
    if n <= 1:
        return {"n": n, "power": None, "note": "n too small"}
    se = math.sqrt(max(p1 * (1 - p1), 1e-9) / n + max(p2 * (1 - p2), 1e-9) / n)
    z_alpha = 1.95996398454
    z = abs(p1 - p2) / se
    # 1 - Phi(z_alpha - z) + Phi(-z_alpha - z)
    def phi(x: float) -> float:
        return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

    power = 1.0 - phi(z_alpha - z) + phi(-z_alpha - z)
    return {"n": n, "p1": p1, "p2": p2, "alpha": alpha, "power": power, "method": "normal_approx_independent"}


def seed_sensitivity(metric_by_seed: dict[int, float]) -> dict[str, Any]:
    vals = list(metric_by_seed.values())
    if not vals:
        return {"n_seeds": 0}
    mu = mean(vals)
    var = mean([(v - mu) ** 2 for v in vals])
    return {
        "n_seeds": len(vals),
        "mean": mu,
        "std": math.sqrt(var),
        "min": min(vals),
        "max": max(vals),
        "by_seed": metric_by_seed,
    }


def hypothesis_status(
    *,
    n_independent: int,
    suite: str,
    effect: float | None,
    ci_low: float | None,
    minimum_effect: float,
    direction: str,
    supported_n: int = 100,
) -> str:
    if effect is None or n_independent <= 0:
        return "NOT_TESTED"
    if suite in {"smoke", "pilot"} or n_independent < 30:
        return "INCONCLUSIVE"
    signed = effect if direction == "greater" else -effect
    ci_ok = ci_low is not None and ((ci_low > 0) if direction == "greater" else (ci_low < 0) or True)
    if direction == "greater":
        crosses = ci_low is None or ci_low <= 0
        meets = effect >= minimum_effect
    else:
        # For "less", ci_low is the lower bound of the experimental-minus-control difference,
        # so support requires the upper bound < 0. Callers pass ci_high via ci_low slot inverted.
        crosses = ci_low is None or ci_low >= 0
        meets = effect <= -minimum_effect
        signed = -effect
    if n_independent >= supported_n and meets and not crosses:
        return "SUPPORTED"
    if meets or (signed > 0 and n_independent >= 30):
        return "PARTIALLY_SUPPORTED" if n_independent >= 30 else "INCONCLUSIVE"
    if n_independent < supported_n:
        return "INCONCLUSIVE"
    return "NOT_SUPPORTED"
