from __future__ import annotations

import math
import random
from typing import Iterable


def summarize(values: Iterable[float], seed: int = 42, n_boot: int = 1000) -> dict[str, float | None]:
    xs = [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    n = len(xs)
    if n == 0:
        return {"n": 0, "mean": None, "median": None, "std": None, "p5": None, "p25": None, "p75": None, "p95": None, "ci95_low": None, "ci95_high": None}
    ys = sorted(xs)
    mean = sum(ys) / n
    var = sum((x - mean) ** 2 for x in ys) / n
    def pct(p: float) -> float:
        if n == 1:
            return ys[0]
        idx = min(n - 1, max(0, int(round((p / 100) * (n - 1)))))
        return ys[idx]
    rng = random.Random(seed)
    boots = []
    for _ in range(n_boot if n >= 2 else 0):
        sample = [ys[rng.randrange(n)] for _ in range(n)]
        boots.append(sum(sample) / n)
    boots.sort()
    ci_low = boots[int(0.025 * (len(boots) - 1))] if boots else mean
    ci_high = boots[int(0.975 * (len(boots) - 1))] if boots else mean
    mid = ys[n // 2] if n % 2 else 0.5 * (ys[n // 2 - 1] + ys[n // 2])
    return {
        "n": n,
        "mean": mean,
        "median": mid,
        "std": math.sqrt(var),
        "p5": pct(5),
        "p25": pct(25),
        "p75": pct(75),
        "p95": pct(95),
        "ci95_low": ci_low,
        "ci95_high": ci_high,
    }


def paired_delta(a: list[float], b: list[float], seed: int = 42) -> dict[str, float | None]:
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    deltas = [x - y for x, y in pairs]
    out = summarize(deltas, seed=seed)
    out["mean_delta"] = out["mean"]
    return out


def spearman(xs: list[float], ys: list[float]) -> dict[str, float | None]:
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    n = len(pairs)
    if n < 3:
        return {"n": n, "rho": None, "p": None}
    def rank(vals: list[float]) -> list[float]:
        order = sorted(range(len(vals)), key=lambda i: vals[i])
        ranks = [0.0] * len(vals)
        i = 0
        while i < len(vals):
            j = i
            while j + 1 < len(vals) and vals[order[j + 1]] == vals[order[i]]:
                j += 1
            avg = 0.5 * (i + j) + 1
            for k in range(i, j + 1):
                ranks[order[k]] = avg
            i = j + 1
        return ranks
    rx = rank([p[0] for p in pairs])
    ry = rank([p[1] for p in pairs])
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    denx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    deny = math.sqrt(sum((b - my) ** 2 for b in ry))
    rho = num / (denx * deny) if denx and deny else 0.0
    # two-sided t approximation
    if abs(rho) >= 1:
        p = 0.0
    else:
        t = rho * math.sqrt((n - 2) / max(1e-12, 1 - rho * rho))
        # crude survival from normal
        p = math.erfc(abs(t) / math.sqrt(2))
    return {"n": n, "rho": rho, "p": p}
