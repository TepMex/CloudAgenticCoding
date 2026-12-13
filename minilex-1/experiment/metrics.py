"""Метрики реконструкции."""

from __future__ import annotations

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
    chunk: int = 200,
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
        # zero reconstructions stay at the worst rank
        bad = norms[sl, 0] < 1e-8
        ranks[sl][bad] = vocab_norm.shape[0]
    return ranks


def summarize(cos: np.ndarray, ranks: np.ndarray, expressed_cos: float = 0.65, expressed_rank: int = 10) -> dict:
    return {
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


def information_cost(
    used: list[np.ndarray],
    weights: list[np.ndarray],
    basis_ids: np.ndarray,
    freqs: np.ndarray,
    mode: str,
    basis_size: int,
) -> dict:
    # Rank-based lexical cost: more frequent words cost fewer bits.
    order = np.argsort(-freqs, kind="mergesort")
    rank = np.empty(len(freqs), dtype=np.float64)
    rank[order] = np.arange(1, len(freqs) + 1)
    harmonic = float(np.sum(1.0 / rank))
    coding = []
    lexical = []
    lengths = []
    index_bits = np.log2(max(basis_size, 2))
    for ids, w in zip(used, weights):
        k = len(ids)
        lengths.append(k)
        if mode == "equal":
            weight_bits = 0.0
        elif mode == "discrete":
            weight_bits = 2.0 * k
        else:
            weight_bits = 8.0 * k
        coding.append(k * index_bits + weight_bits)
        lex = 0.0
        for local in ids:
            gid = int(basis_ids[int(local)])
            p = (1.0 / rank[gid]) / harmonic
            lex += -np.log2(max(p, 1e-12))
        lexical.append(lex)
    return {
        "coding_bits_mean": round(float(np.mean(coding)) if coding else 0.0, 3),
        "lexical_bits_mean": round(float(np.mean(lexical)) if lexical else 0.0, 3),
        "definition_len_mean": round(float(np.mean(lengths)) if lengths else 0.0, 3),
    }
