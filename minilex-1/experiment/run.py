"""Пилот и полный эксперимент."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from experiment.methods import (
    archetypal_basis,
    axis_basis,
    describe_axes,
    dictlearn_basis,
    fit_axes,
    frequency_basis,
    kmeans_basis,
    project,
    random_basis,
)
from experiment.metrics import cosine_rows, information_cost, retrieval, summarize
from experiment.reconstruct import cognate_mask, reconstruct_batch, select_support
from experiment.textutil import is_cognate

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache"
RESULTS = ROOT / "results"

SIZES = [64, 128, 256, 384, 512, 768, 1024, 1536, 2048]
LENGTHS = [2, 4, 8, 16, 32]
MODES = ["continuous", "discrete", "equal"]
METHODS = ["pca_axes", "ica_axes", "kmeans", "archetypal", "dictlearn", "random", "frequency"]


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


def build_basis(method, size, train_ids, emb, freqs, axes_state, scores_pca, scores_ica, seed=42):
    train_x = emb[train_ids]
    size = min(size, len(train_ids))
    if method == "frequency":
        return frequency_basis(train_ids, freqs, size)
    if method == "random":
        return random_basis(train_ids, size, seed=seed)
    if method == "kmeans":
        return kmeans_basis(train_x, train_ids, size, seed=seed)
    if method == "archetypal":
        return archetypal_basis(train_x, train_ids, size, seed=seed)
    if method == "dictlearn":
        return dictlearn_basis(train_x, train_ids, size, seed=seed)
    if method == "pca_axes":
        order = np.argsort(-axes_state["pca_variance"])
        return axis_basis(scores_pca, train_ids, freqs, size, axis_order=order)
    if method == "ica_axes":
        # order by absolute kurtosis of train projections; this orders axes, it is not interpretability
        kurt = []
        for a in range(scores_ica.shape[1]):
            col = scores_ica[:, a]
            c = col - col.mean()
            std = float(c.std()) + 1e-12
            kurt.append(float(np.mean((c / std) ** 4) - 3.0))
        order = np.argsort(-np.abs(np.array(kurt)))
        return axis_basis(scores_ica, train_ids, freqs, size, axis_order=order)
    raise ValueError(method)


def evaluate_config(
    target_ids,
    support,
    basis_ids,
    emb,
    freqs,
    vocab_norm,
    length,
    mode,
    basis_size,
):
    targets = emb[target_ids]
    basis_x = emb[basis_ids]
    recons, weights, used = reconstruct_batch(targets, basis_x, support, length, mode)
    cos = cosine_rows(recons, targets)
    ranks = retrieval(recons, target_ids, vocab_norm)
    summary = summarize(cos, ranks)
    summary.update(information_cost(used, weights, basis_ids, freqs, mode, basis_size))
    # accessibility of definition words, not semantic understandability
    ranks_freq = np.argsort(np.argsort(-freqs))
    mean_def_rank = []
    cognate_hits = 0
    words_needed = False
    summary["_cos"] = cos
    summary["_ranks"] = ranks
    summary["_used"] = used
    summary["_weights"] = weights
    summary["_recons"] = recons
    return summary


def definition_stats(target_ids, used, basis_ids, words, freqs):
    freq_rank = np.empty(len(freqs), dtype=np.int32)
    freq_rank[np.argsort(-freqs, kind="mergesort")] = np.arange(1, len(freqs) + 1)
    def_ranks = []
    cognate_defs = 0
    total = 0
    for tid, ids in zip(target_ids, used):
        total += 1
        hit = False
        for local in ids:
            gid = int(basis_ids[int(local)])
            def_ranks.append(int(freq_rank[gid]))
            if is_cognate(words[int(tid)], words[gid]):
                hit = True
        if hit:
            cognate_defs += 1
    return {
        "definition_freq_rank_mean": round(float(np.mean(def_ranks)) if def_ranks else 0.0, 2),
        "cognate_definition_share": round(cognate_defs / max(total, 1), 4),
    }


def public_summary(summary: dict) -> dict:
    return {k: v for k, v in summary.items() if not k.startswith("_")}


def run(mode: str) -> None:
    t0 = time.time()
    RESULTS.mkdir(parents=True, exist_ok=True)
    words_all, emb_all, meta = load_cache()
    lemmas_all = [w["lemma"] for w in words_all]
    freqs_all = np.array([w["freq"] for w in words_all], dtype=np.float64)
    pos_all = [w.get("pos") or [] for w in words_all]

    if mode == "pilot":
        order = np.load(CACHE / "pilot_order.npy")
        train_local = np.load(CACHE / "pilot_train_idx.npy")
        test_local = np.load(CACHE / "pilot_test_idx.npy")
        # map local pilot indices to global ids
        train_ids = order[train_local]
        test_ids = order[test_local]
        vocab_ids = order
        grid_n = len(test_ids)
        head_n = len(test_ids)
    else:
        train_ids = np.load(CACHE / "train_idx.npy")
        test_ids = np.load(CACHE / "test_idx.npy")
        vocab_ids = np.arange(len(lemmas_all), dtype=np.int32)
        grid_n = 700
        head_n = 1600

    words = lemmas_all
    emb = emb_all
    freqs = freqs_all
    print(f"{mode}: train {len(train_ids)} test {len(test_ids)} vocab {len(vocab_ids)}", flush=True)

    axes_state = fit_axes(emb[train_ids], n_axes=128, seed=42)
    print("axes fitted", "ica_ok", axes_state["ica_ok"], axes_state["ica_error"], "t", round(time.time() - t0, 1), flush=True)
    scores_pca = project(emb[train_ids], axes_state["mean"], axes_state["pca_components"])
    scores_ica = project(emb[train_ids], axes_state["mean"], axes_state["ica_components"])
    pca_axes = describe_axes(scores_pca, train_ids, words, pos_all, freqs, variance=axes_state["pca_variance"])
    ica_axes = describe_axes(scores_ica, train_ids, words, pos_all, freqs, variance=None)

    vocab_norm = emb[vocab_ids] / np.maximum(np.linalg.norm(emb[vocab_ids], axis=1, keepdims=True), 1e-12)
    # retrieval ranks are positions inside vocab_ids; true ids must be mapped
    id_to_vocab = {int(g): i for i, g in enumerate(vocab_ids.tolist())}

    grid_ids = stratified_sample(test_ids, freqs, grid_n, seed=7)
    head_ids = stratified_sample(test_ids, freqs, head_n, seed=11)

    def vocab_positions(global_ids: np.ndarray) -> np.ndarray:
        return np.array([id_to_vocab[int(g)] for g in global_ids], dtype=np.int32)

    grid = []
    bases_saved = {}
    bases_cache = {}

    sizes = [s for s in SIZES if s <= len(train_ids)]

    for method in METHODS:
        for size in sizes:
            tb = time.time()
            basis_ids = build_basis(
                method, size, train_ids, emb, freqs, axes_state, scores_pca, scores_ica
            )
            # basis must stay inside train
            train_set = set(int(x) for x in train_ids)
            if any(int(x) not in train_set for x in basis_ids):
                raise RuntimeError(f"basis leak: {method} {size}")
            bases_cache[(method, size)] = basis_ids
            if size in (256, 384) or method in ("pca_axes", "ica_axes"):
                bases_saved[f"{method}:{size}"] = [words[int(i)] for i in basis_ids]
            basis_x = emb[basis_ids]
            support = select_support(emb[grid_ids], basis_x, kmax=32)
            for length in LENGTHS:
                for weight_mode in MODES:
                    summary = evaluate_config(
                        grid_ids,
                        support,
                        basis_ids,
                        emb,
                        freqs,
                        vocab_norm,
                        length,
                        weight_mode,
                        len(basis_ids),
                    )
                    # ranks were computed against vocab positions, but true ids are global.
                    # Fix: recompute ranks with vocabulary positions.
                    recons = summary["_recons"]
                    ranks = retrieval(recons, vocab_positions(grid_ids), vocab_norm)
                    cos = summary["_cos"]
                    fixed = summarize(cos, ranks)
                    fixed.update(
                        {
                            "coding_bits_mean": summary["coding_bits_mean"],
                            "lexical_bits_mean": summary["lexical_bits_mean"],
                            "definition_len_mean": summary["definition_len_mean"],
                        }
                    )
                    fixed.update(definition_stats(grid_ids, summary["_used"], basis_ids, words, freqs))
                    fixed.update(
                        {
                            "method": method,
                            "size": int(len(basis_ids)),
                            "requested_size": size,
                            "length": length,
                            "weights": weight_mode,
                            "split": "test",
                            "sample": "grid",
                        }
                    )
                    grid.append(fixed)
            print(
                f"  {method} size {size} basis {len(basis_ids)} in {time.time() - tb:.1f}s",
                flush=True,
            )

    # headline evaluation on a larger sample for the hypothesis sizes
    headline = []
    example_words = []
    for method in METHODS:
        for size in (256, 384):
            if size > len(train_ids):
                continue
            basis_ids = bases_cache[(method, size)]
            basis_x = emb[basis_ids]
            support = select_support(emb[head_ids], basis_x, kmax=32)
            for length in (4, 8, 16):
                for weight_mode in MODES:
                    summary = evaluate_config(
                        head_ids,
                        support,
                        basis_ids,
                        emb,
                        freqs,
                        vocab_norm,
                        length,
                        weight_mode,
                        len(basis_ids),
                    )
                    ranks = retrieval(summary["_recons"], vocab_positions(head_ids), vocab_norm)
                    fixed = summarize(summary["_cos"], ranks)
                    fixed.update(
                        {
                            "coding_bits_mean": summary["coding_bits_mean"],
                            "lexical_bits_mean": summary["lexical_bits_mean"],
                            "definition_len_mean": summary["definition_len_mean"],
                        }
                    )
                    fixed.update(definition_stats(head_ids, summary["_used"], basis_ids, words, freqs))
                    fixed.update(
                        {
                            "method": method,
                            "size": int(len(basis_ids)),
                            "requested_size": size,
                            "length": length,
                            "weights": weight_mode,
                            "split": "test",
                            "sample": "headline",
                        }
                    )
                    headline.append(fixed)
                    if length == 8 and weight_mode == "continuous" and method in ("ica_axes", "pca_axes", "frequency", "random"):
                        # keep a few examples
                        if size == 384:
                            pick = np.linspace(0, len(head_ids) - 1, 12, dtype=int)
                            for pi in pick:
                                used = summary["_used"][pi]
                                wts = summary["_weights"][pi]
                                example_words.append(
                                    {
                                        "method": method,
                                        "size": size,
                                        "length": length,
                                        "weights": weight_mode,
                                        "target": words[int(head_ids[pi])],
                                        "definition": [
                                            {
                                                "word": words[int(basis_ids[int(local)])],
                                                "weight": round(float(wts[j]), 3) if j < len(wts) else 1.0,
                                            }
                                            for j, local in enumerate(used)
                                        ],
                                        "cosine": round(float(summary["_cos"][pi]), 4),
                                        "rank": int(ranks[pi]),
                                        "cognate": any(
                                            is_cognate(words[int(head_ids[pi])], words[int(basis_ids[int(local)])])
                                            for local in used
                                        ),
                                    }
                                )
            print(f"  headline {method} {size}", flush=True)

    # cognate ablation
    ablation = []
    abl_ids = head_ids if mode == "pilot" else stratified_sample(test_ids, freqs, 500, seed=19)
    for method in ("pca_axes", "ica_axes", "kmeans", "frequency", "random", "archetypal", "dictlearn"):
        for size in (256, 384):
            if (method, size) not in bases_cache:
                continue
            basis_ids = bases_cache[(method, size)]
            basis_words = [words[int(i)] for i in basis_ids]
            target_words = [words[int(i)] for i in abl_ids]
            mask = cognate_mask(target_words, basis_words)
            basis_x = emb[basis_ids]
            support_free = select_support(emb[abl_ids], basis_x, kmax=32)
            support_blocked = select_support(emb[abl_ids], basis_x, kmax=32, forbidden=mask)
            for label, support in (("allow_cognates", support_free), ("block_cognates", support_blocked)):
                summary = evaluate_config(
                    abl_ids,
                    support,
                    basis_ids,
                    emb,
                    freqs,
                    vocab_norm,
                    8,
                    "continuous",
                    len(basis_ids),
                )
                ranks = retrieval(summary["_recons"], vocab_positions(abl_ids), vocab_norm)
                fixed = summarize(summary["_cos"], ranks)
                fixed.update(definition_stats(abl_ids, summary["_used"], basis_ids, words, freqs))
                fixed.update(
                    {
                        "method": method,
                        "size": size,
                        "length": 8,
                        "weights": "continuous",
                        "cognates": label,
                        "blocked_pairs": int(mask.sum()),
                        "sample": "ablation",
                    }
                )
                ablation.append(fixed)
            print(f"  ablation {method} {size}", flush=True)

    # random baseline variance on headline sample, size 384, length 8, continuous
    random_var = []
    for seed in (42, 43, 44):
        basis_ids = random_basis(train_ids, min(384, len(train_ids)), seed=seed)
        support = select_support(emb[head_ids], emb[basis_ids], kmax=8)
        summary = evaluate_config(
            head_ids, support, basis_ids, emb, freqs, vocab_norm, 8, "continuous", len(basis_ids)
        )
        ranks = retrieval(summary["_recons"], vocab_positions(head_ids), vocab_norm)
        fixed = summarize(summary["_cos"], ranks)
        fixed["seed"] = seed
        random_var.append(fixed)

    # guessing items from ICA 384, length 8, continuous, headline sample
    guess_items = []
    if ("ica_axes", 384) in bases_cache:
        basis_ids = bases_cache[("ica_axes", 384)]
        support = select_support(emb[head_ids], emb[basis_ids], kmax=32)
        summary = evaluate_config(
            head_ids, support, basis_ids, emb, freqs, vocab_norm, 8, "continuous", len(basis_ids)
        )
        ranks = retrieval(summary["_recons"], vocab_positions(head_ids), vocab_norm)
        rng = np.random.default_rng(5)
        picks = rng.choice(len(head_ids), size=min(36, len(head_ids)), replace=False)
        for pi in picks:
            used = summary["_used"][int(pi)]
            guess_items.append(
                {
                    "target": words[int(head_ids[int(pi)])],
                    "definition": [words[int(basis_ids[int(local)])] for local in used],
                    "cosine": round(float(summary["_cos"][int(pi)]), 4),
                    "rank": int(ranks[int(pi)]),
                    "method": "ica_axes",
                    "size": 384,
                    "length": 8,
                }
            )

    axis_diag = {
        "pca_family_axes": int(sum(1 for a in pca_axes if a["stem_share"] >= 0.4)),
        "ica_family_axes": int(sum(1 for a in ica_axes if a["stem_share"] >= 0.4)),
        "pca_mean_stem_share": round(float(np.mean([a["stem_share"] for a in pca_axes])), 4),
        "ica_mean_stem_share": round(float(np.mean([a["stem_share"] for a in ica_axes])), 4),
        "pca_mean_pos_purity": round(float(np.mean([a["pos_purity"] for a in pca_axes])), 4),
        "ica_mean_pos_purity": round(float(np.mean([a["pos_purity"] for a in ica_axes])), 4),
        "n_axes": int(axes_state["n_axes"]),
        "ica_ok": bool(axes_state["ica_ok"]),
        "ica_error": axes_state["ica_error"],
        "pca_variance_sum": round(float(np.sum(axes_state["pca_variance"])), 4),
    }

    payload = {
        "mode": mode,
        "meta": meta,
        "n_train": int(len(train_ids)),
        "n_test": int(len(test_ids)),
        "n_vocab": int(len(vocab_ids)),
        "grid_sample": int(len(grid_ids)),
        "headline_sample": int(len(head_ids)),
        "ablation_sample": int(len(abl_ids)),
        "axis_diagnostics": axis_diag,
        "pca_axes": pca_axes,
        "ica_axes": ica_axes,
        "bases": bases_saved,
        "grid": grid,
        "headline": headline,
        "ablation": ablation,
        "random_variance": random_var,
        "examples": example_words,
        "guess_items": guess_items,
        "elapsed_sec": round(time.time() - t0, 1),
        "notes": {
            "train_only": "PCA, ICA, K-Means, Dictionary Learning, Archetypal Analysis и отбор слов базиса выполнены только на train.",
            "interpretability": "Доля основы и чистота части речи — диагностика словообразовательных семей и грамматики. Это не оценка смысловой понятности. Понятность определений проверяется тестом угадывания.",
            "archetypal": "Archetypal Analysis приближён поиском крайних точек оболочки на подвыборке train.",
            "dictlearn": "Dictionary Learning обучен на подвыборке train, атомы сопоставлены ближайшим словам train.",
            "evaluation": "Метрики сетки посчитаны на стратифицированной выборке отложенных слов. Размер выборки указан в сводке.",
        },
    }
    out = RESULTS / f"{mode}.json"
    out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print("wrote", out, "elapsed", payload["elapsed_sec"], flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["pilot", "full"], required=True)
    args = parser.parse_args()
    run(args.mode)


if __name__ == "__main__":
    main()
