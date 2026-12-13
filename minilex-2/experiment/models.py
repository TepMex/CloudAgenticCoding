"""Обучение семантических базисов и получение активаций."""

from __future__ import annotations

import time

import numpy as np
import torch
from sklearn.decomposition import FastICA, MiniBatchDictionaryLearning, PCA
from torch import nn

from experiment.device import select_device


def _normalize_rows(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.maximum(n, 1e-12)


class SparseAutoencoder(nn.Module):
    def __init__(self, dim: int, n_features: int):
        super().__init__()
        self.encoder = nn.Linear(dim, n_features)
        self.decoder = nn.Linear(n_features, dim, bias=True)
        nn.init.kaiming_uniform_(self.encoder.weight, a=0.1)
        nn.init.zeros_(self.encoder.bias)
        nn.init.kaiming_uniform_(self.decoder.weight, a=0.1)
        nn.init.zeros_(self.decoder.bias)

    def encode(self, x: torch.Tensor, topk: int | None = None) -> torch.Tensor:
        z = torch.relu(self.encoder(x))
        if topk is not None and topk < z.shape[1]:
            values, index = torch.topk(z, k=topk, dim=1)
            masked = torch.zeros_like(z)
            masked.scatter_(1, index, values)
            z = masked
        return z

    def decode(self, z: torch.Tensor) -> torch.Tensor:
        return self.decoder(z)

    def normalize_decoder(self) -> None:
        with torch.no_grad():
            weight = self.decoder.weight
            norms = torch.linalg.norm(weight, dim=0, keepdim=True).clamp_min(1e-8)
            weight.div_(norms)


def train_sae(
    x_fit: np.ndarray,
    n_features: int,
    seed: int,
    kind: str,
    epochs: int,
    batch_size: int,
    l1: float,
    topk: int,
) -> dict:
    device = select_device()
    torch.manual_seed(seed)
    np.random.seed(seed)
    model = SparseAutoencoder(x_fit.shape[1], n_features).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    data = torch.from_numpy(np.asarray(x_fit, dtype=np.float32))
    n = data.shape[0]
    generator = torch.Generator()
    generator.manual_seed(seed)
    model.train()
    last_loss = 0.0
    for _ in range(epochs):
        perm = torch.randperm(n, generator=generator)
        total = 0.0
        steps = 0
        for start in range(0, n, batch_size):
            idx = perm[start : start + batch_size]
            batch = data[idx].to(device)
            opt.zero_grad(set_to_none=True)
            z = model.encode(batch, topk=topk if kind == "sae_topk" else None)
            recon = model.decode(z)
            loss = torch.mean((recon - batch) ** 2)
            if kind == "sae_l1":
                loss = loss + l1 * z.abs().mean()
            loss.backward()
            opt.step()
            model.normalize_decoder()
            total += float(loss.detach().cpu())
            steps += 1
        last_loss = total / max(steps, 1)
    model.eval()
    with torch.no_grad():
        enc_w = model.encoder.weight.detach().cpu().numpy().astype(np.float32)
        enc_b = model.encoder.bias.detach().cpu().numpy().astype(np.float32)
        dec_w = model.decoder.weight.detach().cpu().numpy().T.astype(np.float32)
        dec_b = model.decoder.bias.detach().cpu().numpy().astype(np.float32)
        norms = np.linalg.norm(dec_w, axis=1)
    return {
        "kind": kind,
        "enc_w": enc_w,
        "enc_b": enc_b,
        "decoder": dec_w,
        "dec_b": dec_b,
        "decoder_norm_mean": float(np.mean(norms)),
        "decoder_norm_std": float(np.std(norms)),
        "train_loss": float(last_loss),
        "device": str(device),
        "n_features": int(n_features),
    }


def encode_sae(model: dict, x: np.ndarray, batch_size: int = 2048) -> np.ndarray:
    enc_w = model["enc_w"]
    enc_b = model["enc_b"]
    out = np.empty((len(x), enc_w.shape[0]), dtype=np.float32)
    for start in range(0, len(x), batch_size):
        sl = slice(start, min(len(x), start + batch_size))
        z = np.maximum(x[sl] @ enc_w.T + enc_b, 0.0)
        out[sl] = z.astype(np.float32)
    return out


def decode_linear(weights: np.ndarray, decoder: np.ndarray, bias: np.ndarray | None, mean: np.ndarray) -> np.ndarray:
    recon = weights @ decoder
    if bias is not None:
        recon = recon + bias
    return (recon + mean).astype(np.float32)


def fit_dictionary(x_fit: np.ndarray, n_features: int, seed: int, mode: str) -> dict:
    n_features = min(n_features, max(2, len(x_fit) - 1))
    iterations = 18 if mode == "pilot" else 12
    model = MiniBatchDictionaryLearning(
        n_components=n_features,
        random_state=seed,
        max_iter=iterations,
        batch_size=256,
        transform_algorithm="lasso_cd",
        transform_alpha=0.05,
        positive_code=True,
        positive_dict=False,
        fit_algorithm="cd",
    )
    model.fit(x_fit)
    dictionary = np.asarray(model.components_, dtype=np.float32)
    return {
        "kind": "dictlearn",
        "decoder": dictionary,
        "n_features": int(dictionary.shape[0]),
        "model": model,
    }


def encode_dictionary(model: dict, x: np.ndarray) -> np.ndarray:
    codes = model["model"].transform(x)
    return np.maximum(np.asarray(codes, dtype=np.float32), 0.0)


def _pos_neg(m: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    abs_m = np.abs(m)
    return (abs_m + m) * 0.5, (abs_m - m) * 0.5


def fit_seminmf(x_fit: np.ndarray, n_features: int, seed: int, mode: str) -> dict:
    """Semi-NMF: X ≈ H D, H >= 0, D знаковый. X имеет форму samples x dim."""
    rng = np.random.default_rng(seed)
    n, dim = x_fit.shape
    k = min(n_features, n - 1)
    # subsample for the multiplicative fit if the matrix is large
    limit = 6000 if mode == "pilot" else 10000
    if n > limit:
        take = rng.choice(n, size=limit, replace=False)
        x = x_fit[take]
    else:
        x = x_fit
    n_fit = len(x)
    h = rng.random((n_fit, k), dtype=np.float32) + 0.1
    # initialize dictionary with random fit rows
    pick = rng.choice(n_fit, size=k, replace=False)
    d = x[pick].astype(np.float32).copy()
    iterations = 28 if mode == "pilot" else 22
    for _ in range(iterations):
        gram = d @ d.T
        gp, gn = _pos_neg(gram)
        xd = x @ d.T
        xp, xn = _pos_neg(xd)
        numer = xp + h @ gn
        denom = xn + h @ gp
        h *= np.sqrt(np.maximum(numer, 1e-12) / np.maximum(denom, 1e-12))
        # D = (H^T H + eps I)^{-1} H^T X
        ht_h = h.T @ h
        ht_h.flat[:: k + 1] += 1e-4
        try:
            d = np.linalg.solve(ht_h, h.T @ x).astype(np.float32)
        except np.linalg.LinAlgError:
            d = (np.linalg.pinv(ht_h) @ (h.T @ x)).astype(np.float32)
    return {
        "kind": "seminmf",
        "decoder": d.astype(np.float32),
        "n_features": int(k),
        "fit_rows": int(n_fit),
    }


def encode_seminmf(model: dict, x: np.ndarray) -> np.ndarray:
    """Неотрицательные коэффициенты проекционным градиентом."""
    d = model["decoder"]
    k = d.shape[0]
    gram = d @ d.T
    # Lipschitz step from spectral norm estimate
    step = 1.0 / (float(np.linalg.norm(gram, ord=2)) + 1e-6)
    h = np.maximum(x @ d.T, 0.0).astype(np.float32)
    target = x @ d.T
    for _ in range(24):
        grad = h @ gram - target
        h = np.maximum(h - step * grad, 0.0)
    return h.astype(np.float32)


def fit_pca(x_fit: np.ndarray, n_features: int, seed: int) -> dict:
    n_comp = min(n_features, x_fit.shape[1], len(x_fit) - 1)
    pca = PCA(n_components=n_comp, random_state=seed, svd_solver="randomized")
    pca.fit(x_fit)
    return {
        "kind": "pca",
        "decoder": pca.components_.astype(np.float32),
        "n_features": int(n_comp),
        "requested": int(n_features),
        "explained_variance_ratio_sum": float(np.sum(pca.explained_variance_ratio_)),
    }


def encode_pca(model: dict, x: np.ndarray) -> np.ndarray:
    return (x @ model["decoder"].T).astype(np.float32)


def fit_ica(x_fit: np.ndarray, n_features: int, seed: int) -> dict:
    n_comp = min(n_features, x_fit.shape[1], len(x_fit) - 1)
    ica = FastICA(
        n_components=n_comp,
        random_state=seed,
        whiten="unit-variance",
        max_iter=280,
        tol=1e-3,
    )
    ok = True
    error = ""
    try:
        ica.fit(x_fit)
        components = ica.components_.astype(np.float32)
        mixing = None
    except Exception as exc:  # noqa: BLE001
        ok = False
        error = str(exc)
        components = np.zeros((n_comp, x_fit.shape[1]), dtype=np.float32)
    return {
        "kind": "ica",
        "decoder": components,
        "n_features": int(n_comp),
        "requested": int(n_features),
        "ica_ok": ok,
        "ica_error": error,
        "mixing": mixing,
        "ica_model": ica if ok else None,
    }


def encode_ica(model: dict, x: np.ndarray) -> np.ndarray:
    if not model.get("ica_ok", True) or model.get("ica_model") is None:
        return np.zeros((len(x), model["n_features"]), dtype=np.float32)
    return np.asarray(model["ica_model"].transform(x), dtype=np.float32)


def fit_random(dim: int, n_features: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    atoms = rng.normal(size=(n_features, dim)).astype(np.float32)
    atoms = _normalize_rows(atoms)
    return {"kind": "random", "decoder": atoms, "n_features": int(n_features)}


def encode_random(model: dict, x: np.ndarray) -> np.ndarray:
    return (x @ model["decoder"].T).astype(np.float32)


def keep_topk(weights: np.ndarray, k: int, signed: bool) -> np.ndarray:
    out = np.zeros_like(weights)
    k = min(k, weights.shape[1])
    if signed:
        score = np.abs(weights)
    else:
        score = np.maximum(weights, 0.0)
    if k >= weights.shape[1]:
        if signed:
            return weights.copy()
        return np.maximum(weights, 0.0)
    idx = np.argpartition(score, -k, axis=1)[:, -k:]
    rows = np.arange(len(weights))[:, None]
    chosen = weights[rows, idx]
    if not signed:
        chosen = np.maximum(chosen, 0.0)
    out[rows, idx] = chosen
    if not signed:
        out[out < 0] = 0
    return out


def apply_activation(weights: np.ndarray, mode: str, signed: bool) -> np.ndarray:
    if mode == "continuous":
        return weights
    out = weights.copy()
    for i in range(len(out)):
        row = out[i]
        active = np.abs(row) > 1e-8
        if not np.any(active):
            continue
        if mode == "binary":
            if signed:
                row[active] = np.sign(row[active])
            else:
                row[active] = 1.0
        elif mode == "quantized":
            mag = np.abs(row[active])
            peak = float(mag.max())
            if peak <= 0:
                continue
            scaled = mag / peak * 4.0
            q = np.clip(np.rint(scaled), 1, 4)
            if signed:
                row[active] = np.sign(row[active]) * q
            else:
                row[active] = q
        out[i] = row
    return out


def reconstruct_from_weights(
    weights: np.ndarray,
    decoder: np.ndarray,
    bias: np.ndarray | None,
    mean: np.ndarray,
    signed: bool,
    activation: str,
) -> np.ndarray:
    used = apply_activation(weights, activation, signed)
    # quantized and binary change scale; least-squares rescale keeps the comparison about support
    recon_c = used @ decoder
    if activation != "continuous":
        base = weights @ decoder
        # match magnitude to the continuous reconstruction direction without using the target
        num = np.sum(recon_c * base, axis=1)
        den = np.sum(recon_c * recon_c, axis=1) + 1e-12
        scale = np.where(np.abs(num) > 0, num / den, 1.0)
        recon_c = recon_c * scale[:, None]
    if bias is not None:
        recon_c = recon_c + bias
    return (recon_c + mean).astype(np.float32)


def decoder_diagnostics(decoder: np.ndarray, activations: np.ndarray, dead_threshold: float = 0.001) -> dict:
    norms = np.linalg.norm(decoder, axis=1)
    freq = np.mean(np.abs(activations) > 1e-6, axis=0)
    dead = float(np.mean(freq < dead_threshold))
    unit = _normalize_rows(decoder)
    # duplication on a sample of pairs if the dictionary is large
    n = len(unit)
    if n <= 1:
        dup_mean = 0.0
        dup_share = 0.0
    else:
        sims = unit @ unit.T
        np.fill_diagonal(sims, -1.0)
        nearest = sims.max(axis=1)
        dup_mean = float(np.mean(nearest))
        dup_share = float(np.mean(nearest > 0.90))
    return {
        "decoder_norm_mean": round(float(np.mean(norms)), 4),
        "decoder_norm_std": round(float(np.std(norms)), 4),
        "dead_share": round(dead, 4),
        "activation_freq_mean": round(float(np.mean(freq)), 5),
        "activation_freq_median": round(float(np.median(freq)), 5),
        "duplicate_nearest_cosine_mean": round(dup_mean, 4),
        "duplicate_pair_share": round(dup_share, 4),
    }


def train_method(method: str, x_fit_centered: np.ndarray, size: int, seed: int, cfg: dict, mode: str) -> dict:
    t0 = time.time()
    if method in ("sae_l1", "sae_topk"):
        model = train_sae(
            x_fit_centered,
            size,
            seed,
            method,
            epochs=cfg["pilot_epochs"] if mode == "pilot" else cfg["full_epochs"],
            batch_size=cfg["batch_size"],
            l1=cfg["sae_l1"],
            topk=cfg["sae_topk_train_k"],
        )
    elif method == "dictlearn":
        model = fit_dictionary(x_fit_centered, size, seed, mode)
    elif method == "seminmf":
        model = fit_seminmf(x_fit_centered, size, seed, mode)
    elif method == "pca":
        model = fit_pca(x_fit_centered, size, seed)
    elif method == "ica":
        model = fit_ica(x_fit_centered, size, seed)
    elif method == "random":
        model = fit_random(x_fit_centered.shape[1], size, seed)
    else:
        raise ValueError(method)
    model["train_sec"] = round(time.time() - t0, 3)
    model["method"] = method
    model["seed"] = seed
    model["requested_size"] = size
    return model


def encode_method(model: dict, x_centered: np.ndarray) -> np.ndarray:
    method = model["method"]
    if method in ("sae_l1", "sae_topk"):
        return encode_sae(model, x_centered)
    if method == "dictlearn":
        return encode_dictionary(model, x_centered)
    if method == "seminmf":
        return encode_seminmf(model, x_centered)
    if method == "pca":
        return encode_pca(model, x_centered)
    if method == "ica":
        return encode_ica(model, x_centered)
    if method == "random":
        return encode_random(model, x_centered)
    raise ValueError(method)


def is_signed(method: str) -> bool:
    return method in ("pca", "ica", "random")
