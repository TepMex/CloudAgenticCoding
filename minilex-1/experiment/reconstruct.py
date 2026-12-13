"""Неотрицательная разреженная реконструкция."""

from __future__ import annotations

import numpy as np
from scipy.optimize import nnls

from experiment.textutil import is_cognate


def select_support(
    targets: np.ndarray,
    basis_x: np.ndarray,
    kmax: int,
    forbidden: np.ndarray | None = None,
) -> np.ndarray:
    """Жадный отбор атомов по положительной корреляции с остатком.

    forbidden: булева матрица (n_targets, n_basis), True — атом нельзя брать.
    """
    n, _ = targets.shape
    b = basis_x.shape[0]
    kmax = min(kmax, b)
    residual = targets.astype(np.float32).copy()
    chosen = np.full((n, kmax), -1, dtype=np.int32)
    taken = np.zeros((n, b), dtype=bool)
    if forbidden is not None:
        taken |= forbidden
    basis_norm = basis_x / np.maximum(np.linalg.norm(basis_x, axis=1, keepdims=True), 1e-12)
    for step in range(kmax):
        scores = residual @ basis_norm.T
        scores[taken] = -np.inf
        best = np.argmax(scores, axis=1)
        best_score = scores[np.arange(n), best]
        ok = np.isfinite(best_score) & (best_score > 0)
        chosen[ok, step] = best[ok]
        taken[np.arange(n)[ok], best[ok]] = True
        # residual update with a non-negative projection onto the chosen atom
        idx = np.arange(n)[ok]
        atoms = basis_x[best[ok]]
        denom = np.sum(atoms * atoms, axis=1) + 1e-12
        coef = np.maximum(0.0, np.sum(residual[idx] * atoms, axis=1) / denom)
        residual[idx] -= coef[:, None] * atoms
    return chosen


def fit_weights(target: np.ndarray, atoms: np.ndarray, mode: str) -> tuple[np.ndarray, np.ndarray]:
    """Вернуть реконструкцию и веса для выбранных атомов."""
    if len(atoms) == 0:
        return np.zeros_like(target), np.zeros(0, dtype=np.float32)
    if mode == "equal":
        w = np.ones(len(atoms), dtype=np.float32)
        recon = atoms.mean(axis=0)
        return recon.astype(np.float32), w
    # continuous NNLS on selected atoms
    try:
        w, _ = nnls(atoms.T, target, maxiter=80)
    except Exception:  # noqa: BLE001
        w = np.ones(len(atoms), dtype=np.float64)
    w = np.maximum(w, 0.0)
    if mode == "discrete":
        if float(w.max()) > 0:
            scaled = w / float(w.max()) * 4.0
            q = np.clip(np.rint(scaled), 1, 4)
        else:
            q = np.ones_like(w)
        # zero continuous weights still stay in the definition with weight 1
        q = np.where(w > 0, q, 1.0)
        recon = q @ atoms
        return recon.astype(np.float32), q.astype(np.float32)
    if float(w.sum()) <= 0:
        w = np.ones(len(atoms), dtype=np.float64)
    recon = w @ atoms
    return recon.astype(np.float32), w.astype(np.float32)


def reconstruct_batch(
    targets: np.ndarray,
    basis_x: np.ndarray,
    support: np.ndarray,
    length: int,
    mode: str,
) -> tuple[np.ndarray, list[np.ndarray], list[np.ndarray]]:
    n = len(targets)
    recons = np.zeros_like(targets, dtype=np.float32)
    weights = []
    used = []
    for i in range(n):
        ids = [int(j) for j in support[i, :length] if int(j) >= 0]
        used.append(np.array(ids, dtype=np.int32))
        if not ids:
            weights.append(np.zeros(0, dtype=np.float32))
            continue
        recon, w = fit_weights(targets[i], basis_x[ids], mode)
        recons[i] = recon
        weights.append(w)
    return recons, weights, used


def cognate_mask(target_words: list[str], basis_words: list[str]) -> np.ndarray:
    mask = np.zeros((len(target_words), len(basis_words)), dtype=bool)
    for i, tw in enumerate(target_words):
        for j, bw in enumerate(basis_words):
            if is_cognate(tw, bw):
                mask[i, j] = True
    return mask
