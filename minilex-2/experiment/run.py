"""Пилот и полный эксперимент minilex-2 с checkpoints."""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np

from experiment.controls import run_control
from experiment.device import device_name
from experiment.interpret import describe_features, embed_umap, match_features, top_words_for_match
from experiment.metrics import (
    bootstrap_ci,
    cosine_rows,
    information_metrics,
    nearest_ids,
    retrieval,
    seed_ci,
    summarize,
)
from experiment.models import (
    decoder_diagnostics,
    encode_method,
    is_signed,
    keep_topk,
    reconstruct_from_weights,
    train_method,
)

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache"
RESULTS = ROOT / "results"
CONFIG = json.loads((ROOT / "configs" / "default.json").read_text(encoding="utf-8"))

CONTROL_NAMES = [
    "real_random_words",
    "real_gaussian_basis",
    "real_cov_basis",
    "gaussian_embeddings",
    "cov_embeddings",
    "whitened_real",
]
SPARSE_METHODS = ["sae_l1", "sae_topk", "dictlearn", "seminmf"]
ACTIVATIONS = ["continuous", "quantized", "binary"]


def load_cache():
    words = json.loads((CACHE / "words.json").read_text(encoding="utf-8"))
    emb = np.load(CACHE / "embeddings.npy")
    meta = json.loads((CACHE / "meta.json").read_text(encoding="utf-8"))
    return words, emb, meta


def stratified_sample(indices: np.ndarray, freqs: np.ndarray, n: int, seed: int) -> np.ndarray:
    if len(indices) <= n:
        return indices.copy()
    rng = np.random.default_rng(seed)
    order = indices[np.argsort(-freqs[indices], kind="mergesort")]
    bins = np.array_split(order, 8)
    take = []
    per = max(1, n // len(bins))
    for b in bins:
        if len(b) <= per:
            take.append(b)
        else:
            take.append(rng.choice(b, size=per, replace=False))
    out = np.concatenate(take)
    if len(out) > n:
        out = rng.choice(out, size=n, replace=False)
    return out.astype(np.int32)


def checkpoint_path(mode: str, key: str) -> Path:
    path = RESULTS / "checkpoints" / mode
    path.mkdir(parents=True, exist_ok=True)
    return path / f"{key}.json"


def save_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = []
    for row in rows:
        for key in row:
            if key not in keys and not key.startswith("_"):
                keys.append(key)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in keys})


def public_row(row: dict) -> dict:
    return {k: v for k, v in row.items() if not str(k).startswith("_")}


def reconstruct_ica(model: dict, weights: np.ndarray, activation: str, mean: np.ndarray) -> np.ndarray:
    from experiment.models import apply_activation

    used = apply_activation(weights, activation, True)
    ica = model.get("ica_model")
    if ica is None:
        return np.zeros((len(weights), len(mean)), dtype=np.float32)
    recon_c = np.asarray(ica.inverse_transform(used), dtype=np.float32)
    if activation != "continuous":
        base = np.asarray(ica.inverse_transform(weights), dtype=np.float32)
        num = np.sum(recon_c * base, axis=1)
        den = np.sum(recon_c * recon_c, axis=1) + 1e-12
        scale = np.where(np.abs(num) > 0, num / den, 1.0)
        recon_c = recon_c * scale[:, None]
    return (recon_c + mean).astype(np.float32)


def reconstruct(model: dict, weights: np.ndarray, mean: np.ndarray, activation: str) -> np.ndarray:
    if model["method"] == "ica":
        return reconstruct_ica(model, weights, activation, mean)
    bias = model.get("dec_b")
    return reconstruct_from_weights(
        weights,
        model["decoder"],
        bias,
        mean,
        is_signed(model["method"]),
        activation,
    )


def evaluate_weights(
    model: dict,
    weights: np.ndarray,
    target_ids: np.ndarray,
    emb: np.ndarray,
    mean: np.ndarray,
    vocab_ids: np.ndarray,
    vocab_norm: np.ndarray,
    id_to_pos: dict,
    k: int,
    activation: str,
    split: str,
    sample: str,
    diagnostics: dict | None = None,
) -> dict:
    signed = is_signed(model["method"])
    sparse = keep_topk(weights, k, signed)
    recons = reconstruct(model, sparse, mean, activation)
    targets = emb[target_ids]
    cos = cosine_rows(recons, targets)
    true_pos = np.array([id_to_pos[int(g)] for g in target_ids], dtype=np.int32)
    ranks = retrieval(recons, true_pos, vocab_norm)
    summary = summarize(cos, ranks, targets, recons)
    summary.update(
        information_metrics(
            sparse,
            int(model["decoder"].shape[0]),
            emb.shape[1],
            len(emb),
            len(vocab_ids),
            activation,
        )
    )
    summary.update(
        {
            "method": model["method"],
            "size": int(model["decoder"].shape[0]),
            "requested_size": int(model.get("requested_size", model["decoder"].shape[0])),
            "k": int(k),
            "activation": activation,
            "seed": int(model.get("seed", 42)),
            "split": split,
            "sample": sample,
            "signed_baseline": signed,
        }
    )
    if diagnostics:
        summary.update(diagnostics)
    summary["_cos"] = cos
    summary["_ranks"] = ranks
    summary["_recons"] = recons
    summary["_sparse"] = sparse
    return summary


def choose_best(rows: list[dict]) -> dict | None:
    candidates = [r for r in rows if r["method"] in SPARSE_METHODS and r["activation"] == "continuous" and r["split"] == "validation"]
    if not candidates:
        return None
    viable = [r for r in candidates if r.get("dead_share", 0.0) < 0.50]
    pool = viable if viable else candidates
    pool = sorted(pool, key=lambda r: (r["expressed_share"], r["cosine_mean"]), reverse=True)
    return pool[0]


def run(mode: str, force: bool = False) -> None:
    t0 = time.time()
    RESULTS.mkdir(parents=True, exist_ok=True)
    words_all, emb, meta = load_cache()
    lemmas = [w["lemma"] for w in words_all]
    freqs = np.array([w["freq"] for w in words_all], dtype=np.float64)
    pos_lists = [w.get("pos") or [] for w in words_all]

    if mode == "pilot":
        fit_ids = np.load(CACHE / "pilot_fit_idx.npy")
        val_ids = np.load(CACHE / "pilot_val_idx.npy")
        test_ids = np.load(CACHE / "pilot_test_global.npy")
        vocab_ids = np.load(CACHE / "pilot_order.npy")
        val_eval = val_ids
        test_eval = test_ids
    else:
        fit_ids = np.load(CACHE / "fit_idx.npy")
        val_ids = np.load(CACHE / "val_idx.npy")
        test_ids = np.load(CACHE / "test_idx.npy")
        vocab_ids = np.arange(len(lemmas), dtype=np.int32)
        val_eval = stratified_sample(val_ids, freqs, 700, seed=7)
        test_eval = stratified_sample(test_ids, freqs, 1000, seed=11)

    print(
        f"{mode}: fit {len(fit_ids)} val {len(val_ids)} test {len(test_ids)} "
        f"eval val {len(val_eval)} eval test {len(test_eval)} device {device_name()}",
        flush=True,
    )

    mean = emb[fit_ids].mean(axis=0).astype(np.float32)
    x_fit = (emb[fit_ids] - mean).astype(np.float32)
    id_to_pos = {int(g): i for i, g in enumerate(vocab_ids.tolist())}
    vocab_norm = emb[vocab_ids] / np.maximum(np.linalg.norm(emb[vocab_ids], axis=1, keepdims=True), 1e-12)

    sizes = [s for s in CONFIG["sizes"] if s <= max(len(fit_ids) - 1, 2)]
    # dictionary learning and semi-NMF can use sizes larger than fit count only up to fit-1
    ks = CONFIG["ks"]
    methods = CONFIG["methods"]

    grid = []
    trained: dict[tuple, dict] = {}
    diagnostics_rows = []
    timings = []

    diag_ids = fit_ids if len(fit_ids) <= 4000 else stratified_sample(fit_ids, freqs, 4000, seed=3)
    x_diag = (emb[diag_ids] - mean).astype(np.float32)
    x_val = (emb[val_eval] - mean).astype(np.float32)
    x_test = (emb[test_eval] - mean).astype(np.float32)

    for method in methods:
        for size in sizes:
            key = f"{method}_{size}_42"
            ckpt = checkpoint_path(mode, key)
            tb = time.time()
            model = train_method(method, x_fit, size, 42, CONFIG, mode)
            trained[(method, size)] = model
            acts_diag = encode_method(model, x_diag)
            diag = decoder_diagnostics(model["decoder"], acts_diag, CONFIG["dead_threshold"])
            diag.update(
                {
                    "method": method,
                    "size": int(model["decoder"].shape[0]),
                    "requested_size": size,
                    "decoder_norm_mean_train": round(float(model.get("decoder_norm_mean", diag["decoder_norm_mean"])), 4),
                    "decoder_norm_std_train": round(float(model.get("decoder_norm_std", diag["decoder_norm_std"])), 4),
                    "train_sec": model["train_sec"],
                    "ica_ok": model.get("ica_ok", True),
                    "ica_error": model.get("ica_error", ""),
                }
            )
            diagnostics_rows.append(diag)
            acts_val = encode_method(model, x_val)
            acts_test = encode_method(model, x_test)
            rows_here = []
            for k in ks:
                for split, acts, ids, sample in (
                    ("validation", acts_val, val_eval, "val"),
                    ("test", acts_test, test_eval, "grid"),
                ):
                    summary = evaluate_weights(
                        model,
                        acts,
                        ids,
                        emb,
                        mean,
                        vocab_ids,
                        vocab_norm,
                        id_to_pos,
                        k,
                        "continuous",
                        split,
                        sample,
                        diag,
                    )
                    row = public_row(summary)
                    rows_here.append(row)
                    grid.append(row)
            elapsed = round(time.time() - tb, 2)
            timings.append({"stage": "grid", "method": method, "size": size, "sec": elapsed})
            save_json(ckpt, {"rows": rows_here, "diagnostics": diag, "sec": elapsed})
            print(f"  {method} size {size} actual {model['decoder'].shape[0]} in {elapsed:.1f}s", flush=True)
            # keep only models that may be needed later; drop ICA internals after use except selected
            if method == "ica":
                model["ica_model_kept"] = True

    best = choose_best(grid)
    if best is None:
        raise RuntimeError("no validation candidate")
    print("selected", best["method"], best["size"], best["k"], best["expressed_share"], best["cosine_mean"], flush=True)

    # activation comparison
    activation_rows = []
    act_sizes = sorted({256, 512, 1024, int(best["size"])})
    act_ks = sorted({8, 16, int(best["k"])})
    for method in methods:
        for size in act_sizes:
            model = trained.get((method, size))
            if model is None:
                # size may have been stored under requested size; models keyed by requested size
                model = trained.get((method, size))
            if model is None:
                continue
            acts_test = encode_method(model, x_test)
            diag = next(d for d in diagnostics_rows if d["method"] == method and d["requested_size"] == size)
            for k in act_ks:
                for activation in ACTIVATIONS:
                    summary = evaluate_weights(
                        model,
                        acts_test,
                        test_eval,
                        emb,
                        mean,
                        vocab_ids,
                        vocab_norm,
                        id_to_pos,
                        k,
                        activation,
                        "test",
                        "activation",
                        diag,
                    )
                    activation_rows.append(public_row(summary))
            print(f"  activations {method} {size}", flush=True)

    # controls
    control_rows = []
    control_pairs = [(CONFIG["control_size"], CONFIG["control_k"])]
    selected_pair = (int(best["requested_size"]), int(best["k"]))
    if selected_pair not in control_pairs:
        control_pairs.append(selected_pair)
    for size, k in control_pairs:
        for name in CONTROL_NAMES:
            for seed in CONFIG["control_seeds"]:
                tb = time.time()
                row = run_control(name, seed, emb, fit_ids, test_eval, vocab_ids, size, k)
                row["sec"] = round(time.time() - tb, 3)
                row["split"] = "test"
                control_rows.append(row)
            print(f"  control {name} size {size} k {k}", flush=True)

    control_summary = []
    for size, k in control_pairs:
        for name in CONTROL_NAMES:
            subset = [r for r in control_rows if r["control"] == name and r["size"] == size and r["k"] == k]
            # size stored is actual atom count
            if not subset:
                subset = [r for r in control_rows if r["control"] == name and r["k"] == k and r.get("requested_size", r["size"]) == size]
            item = {"control": name, "size": size, "k": k, "n_seeds": len(subset)}
            for metric in ("cosine_mean", "cosine_median", "expressed_share", "recall1", "recall5", "recall10", "mrr", "mse", "explained_variance"):
                item[metric] = seed_ci([float(r[metric]) for r in subset if metric in r])
            control_summary.append(item)

    # selected model details
    selected_model = trained[(best["method"], int(best["requested_size"]))]
    selected_k = int(best["k"])
    selected_method = best["method"]

    # bootstrap CI for selected test cosine
    acts_test_sel = encode_method(selected_model, x_test)
    selected_eval = evaluate_weights(
        selected_model,
        acts_test_sel,
        test_eval,
        emb,
        mean,
        vocab_ids,
        vocab_norm,
        id_to_pos,
        selected_k,
        "continuous",
        "test",
        "selected",
    )
    selected_ci = {
        "cosine_mean": bootstrap_ci(selected_eval["_cos"]),
        "expressed": bootstrap_ci(
            ((selected_eval["_cos"] >= 0.65) & (selected_eval["_ranks"] <= 10)).astype(np.float64)
        ),
    }

    # stability across seeds
    stability = []
    stability_models = {42: selected_model}
    desc_ids = fit_ids if len(fit_ids) <= 8000 else stratified_sample(fit_ids, freqs, 8000, seed=5)
    x_desc = (emb[desc_ids] - mean).astype(np.float32)
    acts_desc = encode_method(selected_model, x_desc)
    for seed in (43, 44):
        other = train_method(selected_method, x_fit, int(best["requested_size"]), seed, CONFIG, mode)
        stability_models[seed] = other
        acts_other = encode_method(other, x_desc)
        words_a = top_words_for_match(acts_desc, desc_ids, lemmas, 10)
        words_b = top_words_for_match(acts_other, desc_ids, lemmas, 10)
        matched = match_features(selected_model["decoder"], other["decoder"], acts_desc, acts_other, words_a, words_b)
        matched.update({"seed_a": 42, "seed_b": seed, "method": selected_method, "size": int(selected_model["decoder"].shape[0])})
        stability.append(matched)
        print(f"  stability seed {seed}", flush=True)

    # interpretation
    features = describe_features(
        acts_desc,
        selected_model["decoder"],
        desc_ids,
        lemmas,
        pos_lists,
        emb,
        other=np.load(CACHE / "word2vec.npy") if (CACHE / "word2vec.npy").exists() else None,
        other_ok=np.load(CACHE / "word2vec_found.npy") if (CACHE / "word2vec_found.npy").exists() else None,
    )
    coords, embed_method = embed_umap(selected_model["decoder"])
    for feat in features:
        idx = feat["index"]
        if idx < len(coords):
            feat["x"] = round(float(coords[idx, 0]), 4)
            feat["y"] = round(float(coords[idx, 1]), 4)
    embed_note = embed_method

    class_counts: dict[str, int] = {}
    for feat in features:
        class_counts[feat["class"]] = class_counts.get(feat["class"], 0) + 1

    # representatives: nearest fit word to each decoder vector
    fit_norm = emb[fit_ids] / np.maximum(np.linalg.norm(emb[fit_ids], axis=1, keepdims=True), 1e-12)
    dec = selected_model["decoder"]
    dec_norm = dec / np.maximum(np.linalg.norm(dec, axis=1, keepdims=True), 1e-12)
    representatives = []
    for start in range(0, len(dec), 256):
        sims = dec_norm[start : start + 256] @ fit_norm.T
        local = np.argmax(sims, axis=1)
        for j, li in enumerate(local):
            representatives.append(int(fit_ids[int(li)]))

    # minimal language comparison on test sample
    sparse_sel = keep_topk(acts_test_sel, selected_k, is_signed(selected_method))
    language = {}
    for activation in ACTIVATIONS:
        latent = reconstruct(selected_model, sparse_sel, mean, activation)
        # representative reconstruction
        rep = np.zeros_like(latent)
        used_acts = sparse_sel
        from experiment.models import apply_activation

        shown = apply_activation(used_acts, activation, is_signed(selected_method))
        for i in range(len(test_eval)):
            active = np.flatnonzero(np.abs(shown[i]) > 1e-8)
            if len(active) == 0:
                continue
            vecs = emb[np.array([representatives[int(a)] for a in active])]
            w = shown[i, active]
            if activation != "continuous":
                w = np.abs(w)
            rep[i] = w @ vecs
        lat_cos = cosine_rows(latent, emb[test_eval])
        rep_cos = cosine_rows(rep, emb[test_eval])
        true_pos = np.array([id_to_pos[int(g)] for g in test_eval], dtype=np.int32)
        lat_ranks = retrieval(latent, true_pos, vocab_norm)
        rep_ranks = retrieval(rep, true_pos, vocab_norm)
        lat_sum = summarize(lat_cos, lat_ranks, emb[test_eval], latent)
        rep_sum = summarize(rep_cos, rep_ranks, emb[test_eval], rep)
        language[activation] = {
            "latent": lat_sum,
            "representatives": rep_sum,
            "cosine_drop": round(float(lat_sum["cosine_mean"] - rep_sum["cosine_mean"]), 4),
            "expressed_ratio": round(
                float(rep_sum["expressed_share"] / lat_sum["expressed_share"]) if lat_sum["expressed_share"] else 0.0,
                4,
            ),
        }

    # gallery and guessing items
    lat_cont = reconstruct(selected_model, sparse_sel, mean, "continuous")
    lat_cos = cosine_rows(lat_cont, emb[test_eval])
    true_pos = np.array([id_to_pos[int(g)] for g in test_eval], dtype=np.int32)
    lat_ranks = retrieval(lat_cont, true_pos, vocab_norm)
    near = nearest_ids(lat_cont, vocab_norm)
    order = np.argsort(-lat_cos)
    feature_by_index = {f["index"]: f for f in features}

    def pack_example(i: int) -> dict:
        active = np.flatnonzero(np.abs(sparse_sel[i]) > 1e-8)
        active = active[np.argsort(-np.abs(sparse_sel[i, active]))]
        parts = []
        for a in active[:12]:
            feat = feature_by_index.get(int(a))
            parts.append(
                {
                    "index": int(a),
                    "weight": round(float(sparse_sel[i, a]), 4),
                    "name": feat["name"] if feat else f"признак {int(a)}",
                    "class": feat["class"] if feat else "",
                    "examples": (feat["characteristic"][:6] if feat else []),
                    "representative": lemmas[representatives[int(a)]] if int(a) < len(representatives) else "",
                }
            )
        nearest_word = lemmas[int(vocab_ids[int(near[i])])]
        return {
            "word": lemmas[int(test_eval[i])],
            "cosine": round(float(lat_cos[i]), 4),
            "rank": int(lat_ranks[i]),
            "nearest": nearest_word,
            "parts": parts,
            "guess_auto": nearest_word == lemmas[int(test_eval[i])],
        }

    gallery_good = [pack_example(int(i)) for i in order[:12]]
    gallery_bad = [pack_example(int(i)) for i in order[::-1][:12]]
    mid = order[len(order) // 2 : len(order) // 2 + 6]
    gallery_mid = [pack_example(int(i)) for i in mid]

    rng = np.random.default_rng(5)
    guess_pick = rng.choice(len(test_eval), size=min(36, len(test_eval)), replace=False)
    guess_items = []
    for pi in guess_pick:
        item = pack_example(int(pi))
        guess_items.append(
            {
                "target": item["word"],
                "names": [p["name"] for p in item["parts"]],
                "representatives": [p["representative"] for p in item["parts"]],
                "examples": [p["examples"][:3] for p in item["parts"]],
                "cosine": item["cosine"],
                "rank": item["rank"],
            }
        )

    auto_guess_acc = float(np.mean([lemmas[int(vocab_ids[int(near[i])])] == lemmas[int(test_eval[i])] for i in range(len(test_eval))]))

    # decompositions for the interactive report, all vocabulary words
    print("encoding vocabulary for report", flush=True)
    decompositions = []
    vocab_recons_near = []
    batch = 2048
    for start in range(0, len(vocab_ids), batch):
        ids = vocab_ids[start : start + batch]
        acts = encode_method(selected_model, (emb[ids] - mean).astype(np.float32))
        sparse = keep_topk(acts, selected_k, is_signed(selected_method))
        recons = reconstruct(selected_model, sparse, mean, "continuous")
        cos = cosine_rows(recons, emb[ids])
        near_local = nearest_ids(recons, vocab_norm)
        for i, gid in enumerate(ids):
            active = np.flatnonzero(np.abs(sparse[i]) > 1e-8)
            active = active[np.argsort(-np.abs(sparse[i, active]))][:16]
            decompositions.append(
                {
                    "w": lemmas[int(gid)],
                    "c": round(float(cos[i]), 4),
                    "n": lemmas[int(vocab_ids[int(near_local[i])])],
                    "f": [[int(a), round(float(sparse[i, a]), 4)] for a in active],
                }
            )
        if start % 8192 == 0:
            print(f"  encoded {start}", flush=True)

    # Word2Vec reduced experiment
    w2v_payload = {"available": False}
    w2v_path = CACHE / "word2vec.npy"
    found_path = CACHE / "word2vec_found.npy"
    if w2v_path.exists() and found_path.exists():
        w2v = np.load(w2v_path)
        found = np.load(found_path)
        w2v_payload = run_word2vec(mode, w2v, found, fit_ids, val_eval, test_eval, vocab_ids, freqs, lemmas)

    # save primary model
    model_dir = RESULTS / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        model_dir / f"{mode}_primary.npz",
        decoder=selected_model["decoder"],
        mean=mean,
        representatives=np.array(representatives, dtype=np.int32),
        method=np.array(selected_method),
        k=np.array(selected_k),
    )
    np.savez_compressed(
        RESULTS / f"{mode}_primary.npz",
        decoder=selected_model["decoder"].astype(np.float32),
        mean=mean.astype(np.float32),
        representatives=np.array(representatives, dtype=np.int32),
    )

    payload = {
        "mode": mode,
        "meta": meta,
        "device": device_name(),
        "n_fit": int(len(fit_ids)),
        "n_validation": int(len(val_ids)),
        "n_test": int(len(test_ids)),
        "n_vocab": int(len(vocab_ids)),
        "val_eval": int(len(val_eval)),
        "test_eval": int(len(test_eval)),
        "sizes": sizes,
        "ks": ks,
        "methods": methods,
        "grid": grid,
        "diagnostics": diagnostics_rows,
        "selected": public_row(best),
        "selected_test": public_row(selected_eval),
        "selected_ci": selected_ci,
        "activations": activation_rows,
        "controls": control_rows,
        "control_summary": control_summary,
        "stability": stability,
        "features": features,
        "class_counts": class_counts,
        "embed_method": embed_note,
        "language": language,
        "gallery_good": gallery_good,
        "gallery_bad": gallery_bad,
        "gallery_mid": gallery_mid,
        "guess_items": guess_items,
        "auto_guess_accuracy": round(auto_guess_acc, 4),
        "representatives": [lemmas[i] for i in representatives],
        "decompositions": decompositions,
        "word2vec": w2v_payload,
        "timings": timings,
        "elapsed_sec": round(time.time() - t0, 1),
        "llm": {
            "available": False,
            "reason": "В среде запуска нет доступной LLM и ключей API. Исходные ответы не создавались.",
            "responses": [],
        },
        "notes": {
            "train_only": "Все обучаемые преобразования подогнаны только на fit.",
            "selection": "Конфигурация выбрана по validation: максимум доли выраженных слов, затем средний косинус.",
            "test": "Итоговые сравнения считаются на отложенной выборке test.",
            "ica": "ICA ограничена размерностью пространства. Для запрошенного размера больше фактического числа компонент используется доступное число.",
            "semantic": "Семантическая согласованность использует части речи, морфологию, орфографию и независимое пространство Word2Vec, а не только эмбеддинги обучения.",
            "human": "Человеческое понимание проверяется слепым тестом в отчёте и не заменяется косинусом.",
        },
    }
    save_json(RESULTS / f"{mode}.json", payload)
    write_csv(RESULTS / f"{mode}_grid.csv", grid)
    write_csv(RESULTS / f"{mode}_controls.csv", control_rows)
    write_csv(RESULTS / f"{mode}_activations.csv", activation_rows)
    write_csv(RESULTS / f"{mode}_diagnostics.csv", diagnostics_rows)
    save_json(RESULTS / f"{mode}_timings.json", {"elapsed_sec": payload["elapsed_sec"], "stages": timings, "device": device_name()})
    save_json(RESULTS / f"{mode}_features.json", features)
    save_json(RESULTS / "llm_responses.json", payload["llm"])
    print("wrote", RESULTS / f"{mode}.json", "elapsed", payload["elapsed_sec"], flush=True)


def run_word2vec(mode, w2v, found, fit_ids, val_eval, test_eval, vocab_ids, freqs, lemmas) -> dict:
    """Сокращённый повтор на Word2Vec для слов, у которых есть вектор."""
    t0 = time.time()
    fit = np.array([i for i in fit_ids if found[int(i)]], dtype=np.int32)
    val = np.array([i for i in val_eval if found[int(i)]], dtype=np.int32)
    test = np.array([i for i in test_eval if found[int(i)]], dtype=np.int32)
    vocab = np.array([i for i in vocab_ids if found[int(i)]], dtype=np.int32)
    if len(fit) < 200 or len(test) < 50:
        return {"available": False, "reason": "слишком мало слов с вектором Word2Vec"}
    mean = w2v[fit].mean(axis=0).astype(np.float32)
    x_fit = (w2v[fit] - mean).astype(np.float32)
    sizes = [256, 512, 1024] if mode == "full" else [128, 256, 512]
    methods = ["sae_topk", "dictlearn", "pca", "random"]
    ks = [8, 16]
    id_to_pos = {int(g): i for i, g in enumerate(vocab.tolist())}
    vocab_norm = w2v[vocab] / np.maximum(np.linalg.norm(w2v[vocab], axis=1, keepdims=True), 1e-12)
    rows = []
    for method in methods:
        for size in sizes:
            if size >= len(fit):
                continue
            model = train_method(method, x_fit, size, 42, CONFIG, mode)
            acts_val = encode_method(model, (w2v[val] - mean).astype(np.float32))
            acts_test = encode_method(model, (w2v[test] - mean).astype(np.float32))
            diag_ids = fit[: min(len(fit), 3000)]
            diag = decoder_diagnostics(model["decoder"], encode_method(model, (w2v[diag_ids] - mean).astype(np.float32)))
            for k in ks:
                for split, acts, ids in (("validation", acts_val, val), ("test", acts_test, test)):
                    summary = evaluate_weights(
                        model, acts, ids, w2v, mean, vocab, vocab_norm, id_to_pos, k, "continuous", split, "word2vec", diag
                    )
                    rows.append(public_row(summary))
            print(f"  word2vec {mode} {method} {size}", flush=True)
    control_rows = []
    for name in CONTROL_NAMES:
        for seed in CONFIG["control_seeds"]:
            # controls expect embeddings indexed by global ids
            row = run_control(name, seed, w2v, fit, test, vocab, 512, 8)
            control_rows.append(row)
    control_summary = []
    for name in CONTROL_NAMES:
        subset = [r for r in control_rows if r["control"] == name]
        item = {"control": name, "size": 512, "k": 8, "n_seeds": len(subset)}
        for metric in ("cosine_mean", "expressed_share", "recall10", "mrr"):
            item[metric] = seed_ci([float(r[metric]) for r in subset])
        control_summary.append(item)
    return {
        "available": True,
        "model": "ruscorpora_upos_cbow_300_20_2019",
        "n_fit": int(len(fit)),
        "n_test": int(len(test)),
        "n_vocab": int(len(vocab)),
        "grid": rows,
        "controls": control_rows,
        "control_summary": control_summary,
        "elapsed_sec": round(time.time() - t0, 1),
        "note": "Повтор выполнен на пересечении словаря с классическим Word2Vec CBOW без символьных признаков.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["pilot", "full"], required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    run(args.mode, force=args.force)


if __name__ == "__main__":
    main()
