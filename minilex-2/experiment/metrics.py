"""Геометрические и информационные метрики."""

from __future__ import annotations

import math

import numpy as np


def cosine_rows(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    na = np.linalg.norm(a, axis=1)
    nb = np.linalg.norm(b, axis=1)
    dot = np.sum(a * b, axis=1)
    return dot / np.maximum(na * nb, 1e-12)


def retrieval(
    recons: np.ndarray,
    true_ids: np.ndarray,
    vocab_norm: np.ndarray,
    chunk: int = 180,
) -> np.ndarray:
    n = len(recons)
    ranks = np.full(n, vocab_norm.shape[0], dtype=np.int32)
    norms = np.linalg.norm(recons, axis=1, keepdims=True)
    unit = recons / np.maximum(norms, 1e-12)
    for start in range(0, n, chunk):
        sl = slice(start, min(n, start + chunk))
        sims = unit[sl] @ vocab_norm.T
        ids = true_ids[sl]
        true_sim = sims[np.arange(len(ids)), ids]
        ranks[sl] = 1 + np.sum(sims > true_sim[:, None] + 1e-8, axis=1)
        bad = norms[sl, 0] < 1e-8
        ranks[sl][bad] = vocab_norm.shape[0]
    return ranks


def nearest_ids(recons: np.ndarray, vocab_norm: np.ndarray, chunk: int = 180) -> np.ndarray:
    n = len(recons)
    out = np.zeros(n, dtype=np.int32)
    norms = np.linalg.norm(recons, axis=1, keepdims=True)
    unit = recons / np.maximum(norms, 1e-12)
    for start in range(0, n, chunk):
        sl = slice(start, min(n, start + chunk))
        sims = unit[sl] @ vocab_norm.T
        out[sl] = np.argmax(sims, axis=1).astype(np.int32)
    return out


def explained_variance(targets: np.ndarray, recons: np.ndarray) -> float:
    ss_res = float(np.sum((targets - recons) ** 2))
    centered = targets - targets.mean(axis=0, keepdims=True)
    ss_tot = float(np.sum(centered ** 2))
    if ss_tot <= 1e-12:
        return 0.0
    return 1.0 - ss_res / ss_tot


def summarize(
    cos: np.ndarray,
    ranks: np.ndarray,
    targets: np.ndarray | None = None,
    recons: np.ndarray | None = None,
    expressed_cos: float = 0.65,
    expressed_rank: int = 10,
) -> dict:
    out = {
        "n": int(len(cos)),
        "cosine_mean": round(float(np.mean(cos)), 4),
        "cosine_median": round(float(np.median(cos)), 4),
        "cosine_p25": round(float(np.quantile(cos, 0.25)), 4),
        "cosine_p75": round(float(np.quantile(cos, 0.75)), 4),
        "recall1": round(float(np.mean(ranks <= 1)), 4),
        "recall5": round(float(np.mean(ranks <= 5)), 4),
        "recall10": round(float(np.mean(ranks <= 10)), 4),
        "mrr": round(float(np.mean(1.0 / np.maximum(ranks, 1))), 4),
        "median_rank": round(float(np.median(ranks)), 2),
        "expressed_share": round(float(np.mean((cos >= expressed_cos) & (ranks <= expressed_rank))), 4),
        "share_cos_065": round(float(np.mean(cos >= expressed_cos)), 4),
    }
    if targets is not None and recons is not None:
        out["mse"] = round(float(np.mean((targets - recons) ** 2)), 6)
        out["explained_variance"] = round(float(explained_variance(targets, recons)), 4)
    return out


def activation_entropy(weights: np.ndarray) -> float:
    values = []
    for row in weights:
        active = np.abs(row[np.abs(row) > 1e-8])
        if active.size == 0:
            values.append(0.0)
            continue
        p = active / active.sum()
        values.append(float(-np.sum(p * np.log2(np.maximum(p, 1e-12)))))
    return float(np.mean(values)) if values else 0.0


def information_metrics(
    weights: np.ndarray,
    dict_size: int,
    dim: int,
    n_words: int,
    vocab_size: int,
    activation: str,
) -> dict:
    active_counts = np.sum(np.abs(weights) > 1e-8, axis=1)
    mean_active = float(np.mean(active_counts)) if len(active_counts) else 0.0
    index_bits = math.log2(max(dict_size, 2))
    if activation == "binary":
        weight_bits = 0.0
    elif activation == "quantized":
        weight_bits = 2.0
    else:
        weight_bits = 16.0
    bits = active_counts.astype(np.float64) * (index_bits + weight_bits)
    basis_bits = float(dict_size * dim * 32)
    mean_bits = float(np.mean(bits)) if len(bits) else 0.0
    original_bits = float(dim * 32)
    amortized = mean_bits + basis_bits / max(n_words, 1)
    compression = original_bits / max(amortized, 1e-9)
    usage = np.mean(np.abs(weights) > 1e-8, axis=0)
    usage = usage / max(float(usage.sum()), 1e-12)
    usage_entropy = float(-np.sum(usage * np.log2(np.maximum(usage, 1e-12))))
    return {
        "active_mean": round(mean_active, 3),
        "activation_entropy_mean": round(activation_entropy(weights), 4),
        "usage_entropy": round(usage_entropy, 4),
        "word_bits_mean": round(mean_bits, 3),
        "basis_bits": round(basis_bits, 1),
        "compression_ratio": round(float(compression), 4),
        "index_bits": round(math.log2(max(vocab_size, 2)), 3),
        "original_embedding_bits": round(original_bits, 1),
    }


def bootstrap_ci(values: np.ndarray, n_boot: int = 400, seed: int = 17) -> dict:
    rng = np.random.default_rng(seed)
    values = np.asarray(values, dtype=np.float64)
    if len(values) == 0:
        return {"mean": 0.0, "low": 0.0, "high": 0.0}
    means = np.empty(n_boot, dtype=np.float64)
    n = len(values)
    for i in range(n_boot):
        sample = values[rng.integers(0, n, size=n)]
        means[i] = float(np.mean(sample))
    return {
        "mean": round(float(np.mean(values)), 4),
        "low": round(float(np.quantile(means, 0.025)), 4),
        "high": round(float(np.quantile(means, 0.975)), 4),
    }


def seed_ci(values: list[float]) -> dict:
    arr = np.asarray(values, dtype=np.float64)
    n = len(arr)
    mean = float(np.mean(arr)) if n else 0.0
    if n < 2:
        return {"mean": round(mean, 4), "std": 0.0, "low": round(mean, 4), "high": round(mean, 4), "n": n}
    std = float(np.std(arr, ddof=1))
    # two-sided 95% Student t critical values for small n
    tcrit = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262}
    t = tcrit.get(n, 1.96)
    half = t * std / math.sqrt(n)
    return {
        "mean": round(mean, 4),
        "std": round(std, 4),
        "low": round(mean - half, 4),
        "high": round(mean + half, 4),
        "n": n,
        "half_width": round(half, 4),
    }
