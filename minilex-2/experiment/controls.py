"""Контрольные эксперименты случайной геометрии."""

from __future__ import annotations

import numpy as np
from scipy.optimize import nnls

from experiment.metrics import cosine_rows, information_metrics, retrieval, summarize


def fit_gaussian(x: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu = x.mean(axis=0)
    xc = x - mu
    cov = (xc.T @ xc) / max(len(x) - 1, 1)
    cov = cov + 1e-5 * np.eye(x.shape[1], dtype=np.float64)
    evals, evecs = np.linalg.eigh(cov)
    evals = np.maximum(evals, 1e-8)
    return mu.astype(np.float64), evecs.astype(np.float64), evals.astype(np.float64)


def sample_gaussian(n: int, mu: np.ndarray, evecs: np.ndarray, evals: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    z = rng.normal(size=(n, len(mu)))
    return (mu + (z * np.sqrt(evals)) @ evecs.T).astype(np.float32)


def sparse_reconstruct(targets: np.ndarray, atoms: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Жадный неотрицательный отбор атомов и NNLS. Возвращает реконструкцию и веса."""
    n = len(targets)
    m = len(atoms)
    k = min(k, m)
    residual = targets.astype(np.float32).copy()
    chosen = np.full((n, k), -1, dtype=np.int32)
    taken = np.zeros((n, m), dtype=bool)
    atom_norm = atoms / np.maximum(np.linalg.norm(atoms, axis=1, keepdims=True), 1e-12)
    for step in range(k):
        scores = residual @ atom_norm.T
        scores[taken] = -np.inf
        best = np.argmax(scores, axis=1)
        best_score = scores[np.arange(n), best]
        ok = np.isfinite(best_score) & (best_score > 0)
        chosen[ok, step] = best[ok]
        taken[np.arange(n)[ok], best[ok]] = True
        idx = np.arange(n)[ok]
        picked = atoms[best[ok]]
        denom = np.sum(picked * picked, axis=1) + 1e-12
        coef = np.maximum(0.0, np.sum(residual[idx] * picked, axis=1) / denom)
        residual[idx] -= coef[:, None] * picked
    recons = np.zeros_like(targets, dtype=np.float32)
    weights = np.zeros((n, m), dtype=np.float32)
    for i in range(n):
        ids = [int(j) for j in chosen[i] if int(j) >= 0]
        if not ids:
            continue
        try:
            w, _ = nnls(atoms[ids].T, targets[i], maxiter=60)
        except Exception:  # noqa: BLE001
            w = np.ones(len(ids), dtype=np.float64)
        w = np.maximum(w, 0.0)
        recons[i] = (w @ atoms[ids]).astype(np.float32)
        weights[i, ids] = w.astype(np.float32)
    return recons, weights


def whiten_fit(x_fit: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu = x_fit.mean(axis=0)
    xc = x_fit - mu
    cov = (xc.T @ xc) / max(len(x_fit) - 1, 1)
    evals, evecs = np.linalg.eigh(cov.astype(np.float64))
    evals = np.maximum(evals, 1e-6)
    whitening = (evecs / np.sqrt(evals)) @ evecs.T
    inv = (evecs * np.sqrt(evals)) @ evecs.T
    return mu.astype(np.float32), whitening.astype(np.float32), inv.astype(np.float32)


def evaluate_reconstruction(
    recons: np.ndarray,
    targets: np.ndarray,
    true_pos: np.ndarray,
    vocab_norm: np.ndarray,
    weights: np.ndarray,
    dict_size: int,
    vocab_size: int,
) -> dict:
    cos = cosine_rows(recons, targets)
    ranks = retrieval(recons, true_pos, vocab_norm)
    summary = summarize(cos, ranks, targets, recons)
    summary.update(information_metrics(weights, dict_size, targets.shape[1], len(targets), vocab_size, "continuous"))
    summary["_cos"] = cos
    return summary


def run_control(
    name: str,
    seed: int,
    emb: np.ndarray,
    fit_ids: np.ndarray,
    eval_ids: np.ndarray,
    vocab_ids: np.ndarray,
    size: int,
    k: int,
) -> dict:
    rng = np.random.default_rng(seed)
    x_fit = emb[fit_ids]
    mu, evecs, evals = fit_gaussian(x_fit)
    space = emb
    atoms = None
    inverse = None
    center = None

    if name == "real_random_words":
        pick = rng.choice(fit_ids, size=min(size, len(fit_ids)), replace=False)
        atoms = emb[pick]
        space = emb
    elif name == "real_gaussian_basis":
        atoms = rng.normal(size=(size, emb.shape[1])).astype(np.float32)
        scale = float(np.mean(np.linalg.norm(x_fit, axis=1)))
        atoms *= scale / (np.sqrt(emb.shape[1]) + 1e-8)
        space = emb
    elif name == "real_cov_basis":
        atoms = sample_gaussian(size, mu, evecs, evals, rng)
        space = emb
    elif name == "gaussian_embeddings":
        space = rng.normal(size=emb.shape).astype(np.float32)
        atoms = rng.normal(size=(size, emb.shape[1])).astype(np.float32)
    elif name == "cov_embeddings":
        space = sample_gaussian(len(emb), mu, evecs, evals, rng)
        atoms = sample_gaussian(size, mu, evecs, evals, rng)
    elif name == "whitened_real":
        center, whitening, inverse = whiten_fit(x_fit)
        space = ((emb - center) @ whitening.T).astype(np.float32)
        atoms = rng.normal(size=(size, emb.shape[1])).astype(np.float32)
    else:
        raise ValueError(name)

    targets_space = space[eval_ids]
    recons_space, weights = sparse_reconstruct(targets_space, atoms.astype(np.float32), k)
    if name == "whitened_real":
        recons = (recons_space @ inverse.T) + center
        targets = emb[eval_ids]
        vocab = emb[vocab_ids]
    else:
        recons = recons_space
        targets = space[eval_ids]
        vocab = space[vocab_ids]

    id_to_pos = {int(g): i for i, g in enumerate(vocab_ids.tolist())}
    true_pos = np.array([id_to_pos[int(g)] for g in eval_ids], dtype=np.int32)
    vocab_norm = vocab / np.maximum(np.linalg.norm(vocab, axis=1, keepdims=True), 1e-12)
    summary = evaluate_reconstruction(recons, targets, true_pos, vocab_norm, weights, len(atoms), len(vocab_ids))
    summary.pop("_cos", None)
    summary.update({"control": name, "seed": seed, "size": int(len(atoms)), "k": int(k)})
    return summary
