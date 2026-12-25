from __future__ import annotations

import time
from typing import Any

import torch

from polyglot.experiments.prompts import chat_prompt
from polyglot.v2.context import ContextV2, n_plan, save_experiment
from polyglot.v2.datasets import e11_hard_negatives, load_natural, load_synthetic, take_groups, take_suite
from polyglot.v2.inference import auto_batch_size, batched, hidden_pooled, linear_cka, retrieval_metrics
from polyglot.v2.stats import cluster_bootstrap_ci, hypothesis_status, paired_cluster_diff
from polyglot.v2.store import make_run_id


POOLINGS = ("last", "last_lexical", "mean", "mean_no_special")
LANGS = ("ru", "zh", "en")
PAIRS = (("ru", "zh"), ("zh", "ru"), ("ru", "en"), ("en", "ru"), ("zh", "en"), ("en", "zh"))


def _special_ids(tokenizer) -> set[int]:
    ids = set()
    for value in (tokenizer.eos_token_id, tokenizer.bos_token_id, tokenizer.pad_token_id, tokenizer.unk_token_id):
        if isinstance(value, int) and value >= 0:
            ids.add(value)
    extra = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if isinstance(extra, int) and extra >= 0:
        ids.add(extra)
    return ids


def _texts(rows: list[dict[str, Any]], lang: str, tokenizer, chat: bool) -> list[str]:
    out = []
    for row in rows:
        text = row["text"][lang]
        if chat:
            text = chat_prompt(tokenizer, text, enable_thinking=False)
        out.append(text)
    return out


def _encode_lang(ctx: ContextV2, texts: list[str], pooling: str) -> torch.Tensor:
    device = ctx.loaded.device_info.device
    bs = auto_batch_size(device)
    special = _special_ids(ctx.loaded.tokenizer)
    chunks = []
    for batch in batched(texts, bs):
        chunks.append(hidden_pooled(ctx.loaded.model, ctx.loaded.tokenizer, batch, device, pooling=pooling, special_ids=special))
    return torch.cat(chunks, dim=0)  # [n, layers, dim]


def _layer_metrics(reprs: dict[str, torch.Tensor], rows: list[dict[str, Any]], pooling: str) -> list[dict[str, Any]]:
    n_layers = next(iter(reprs.values())).size(1)
    curve = []
    groups = [str(r.get("group_id") or r.get("semantic_id")) for r in rows]
    for layer in range(n_layers):
        item: dict[str, Any] = {"layer": layer, "pooling": pooling}
        for src, dst in PAIRS:
            metrics = retrieval_metrics(reprs[src][:, layer, :], reprs[dst][:, layer, :])
            for key, value in metrics.items():
                item[f"{src}->{dst}.{key}"] = value
            item[f"cka_{src}_{dst}"] = linear_cka(reprs[src][:, layer, :], reprs[dst][:, layer, :])
        # S_l for RU vs ZH translations vs hard negatives when fields exist.
        ru = reprs["ru"][:, layer, :]
        zh = reprs["zh"][:, layer, :]
        ru_n = torch.nn.functional.normalize(ru, dim=-1)
        zh_n = torch.nn.functional.normalize(zh, dim=-1)
        parallel = (ru_n * zh_n).sum(-1)
        hard_vals = []
        index = {row["sample_id"]: i for i, row in enumerate(rows)}
        for i, row in enumerate(rows):
            negs = e11_hard_negatives(row, rows)
            if not negs:
                # fallback: next different semantic id
                j = (i + 1) % len(rows)
                hard_vals.append(float((ru_n[i] * zh_n[j]).sum().item()))
            else:
                sims = [float((ru_n[i] * zh_n[index[neg["sample_id"]]]).sum().item()) for neg in negs if neg["sample_id"] in index]
                hard_vals.append(sum(sims) / len(sims) if sims else float((ru_n[i] * zh_n[(i + 1) % len(rows)]).sum().item()))
        s_vals = [float(parallel[i].item()) - hard_vals[i] for i in range(len(rows))]
        item["S_l_ru_zh"] = sum(s_vals) / len(s_vals)
        item["S_l_ci"] = cluster_bootstrap_ci(s_vals, groups, n_boot=400, seed=1)
        item["mean_parallel_cos"] = float(parallel.mean().item())
        item["mean_hard_cos"] = sum(hard_vals) / len(hard_vals)
        # centered cosine
        ru_c = ru - ru.mean(0, keepdim=True)
        zh_c = zh - zh.mean(0, keepdim=True)
        item["centered_cos_ru_zh"] = float(
            (torch.nn.functional.normalize(ru_c, dim=-1) * torch.nn.functional.normalize(zh_c, dim=-1)).sum(-1).mean().item()
        )
        curve.append(item)
    return curve


def _maybe_pca(reprs: dict[str, torch.Tensor], layer: int) -> dict[str, Any]:
    try:
        xs = []
        labels = []
        for lang in LANGS:
            xs.append(reprs[lang][:, layer, :])
            labels.extend([lang] * reprs[lang].size(0))
        mat = torch.cat(xs, dim=0)
        mat = mat - mat.mean(0, keepdim=True)
        # 2-component PCA via SVD
        _, _, v = torch.pca_lowrank(mat, q=2)
        coords = mat @ v[:, :2]
        points = []
        n = reprs["ru"].size(0)
        for i, lang in enumerate(labels):
            idx = i % n
            points.append({"lang": lang, "i": idx, "x": float(coords[i, 0]), "y": float(coords[i, 1])})
        # Keep a balanced slice: a prefix of the concatenated list would be Russian-only.
        per_lang = 60
        balanced = []
        for lang in LANGS:
            balanced.extend([p for p in points if p["lang"] == lang][:per_lang])
        return {"layer": layer, "points": balanced}
    except Exception as exc:
        return {"error": str(exc)}


def _linear_probe(train_x: torch.Tensor, train_y: torch.Tensor, test_x: torch.Tensor, test_y: torch.Tensor) -> float:
    # Ridge-like closed form on frozen states; diagnostic only.
    x = torch.cat([train_x, torch.ones(train_x.size(0), 1)], dim=1)
    xtx = x.T @ x + 1e-2 * torch.eye(x.size(1))
    try:
        w = torch.linalg.solve(xtx, x.T @ train_y.float())
    except Exception:
        return float("nan")
    xt = torch.cat([test_x, torch.ones(test_x.size(0), 1)], dim=1)
    pred = (xt @ w > 0.5).long()
    return float((pred == test_y.long()).float().mean().item())


def run_e11_corpus(ctx: ContextV2, rows: list[dict[str, Any]], *, corpus: str, chat: bool, pooling: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    tokenizer = ctx.loaded.tokenizer
    reprs = {}
    for lang in LANGS:
        reprs[lang] = _encode_lang(ctx, _texts(rows, lang, tokenizer, chat), pooling)
    curve = _layer_metrics(reprs, rows, pooling)
    # Choose layer on this slice only if it is validation; otherwise report curve.
    best = max(curve, key=lambda r: r.get("ru->zh.recall@1") or 0)
    pca = _maybe_pca(reprs, int(best["layer"]))
    return {
        "corpus": corpus,
        "chat": chat,
        "pooling": pooling,
        "n": len(rows),
        "n_layers": reprs["ru"].size(1),
        "curve": curve,
        "best_layer_on_this_split": best["layer"],
        "best_ru_zh_recall@1": best.get("ru->zh.recall@1"),
        "pca": pca,
        "elapsed_s": time.perf_counter() - t0,
        "groups": [str(r.get("group_id")) for r in rows],
        "sample_ids": [r.get("sample_id") for r in rows],
    }


def run_e11(ctx: ContextV2) -> dict[str, Any]:
    synth = load_synthetic("E11_E19_parallel.jsonl")
    natural = load_natural("xnli_parallel.jsonl")
    plan_s = n_plan(ctx, len({r["semantic_id"] for r in synth if r.get("split") == "holdout"}), generative=False)
    # Keep full groups so hard negatives remain inside the retrieval pool.
    n_groups = max(2, plan_s["n_actual"])
    syn_hold = take_groups(synth, n_groups, seed=ctx.seed, prefer_split="holdout")
    syn_val = take_groups(synth, max(2, min(n_groups, 8)), seed=ctx.seed + 1, prefer_split="validation")
    syn_train = take_groups(synth, max(2, min(n_groups, 8)), seed=ctx.seed + 2, prefer_split="train")
    pooling = "mean"
    chat = False
    run_id = make_run_id(
        experiment_id="E11v2",
        suite=ctx.suite,
        condition="synthetic-holdout-mean-raw",
        seed=ctx.seed,
        model_id=ctx.loaded.model_id,
        quantization="nf4" if ctx.loaded.quantized else "fp32",
        dataset_hash=ctx.dataset_hash,
    )
    ctx.store.start_run(run_id, {**ctx.provenance, "experiment_id": "E11v2", "suite": ctx.suite, "condition": "synthetic"})
    val_result = run_e11_corpus(ctx, syn_val, corpus="synthetic", chat=False, pooling=pooling)
    chosen_layer = int(val_result["best_layer_on_this_split"])
    hold_result = run_e11_corpus(ctx, syn_hold, corpus="synthetic", chat=False, pooling=pooling)
    # Extra pooling/chat on a small diagnostic slice.
    diag_n = min(8, len(syn_hold))
    diagnostics = []
    for pool in POOLINGS:
        diagnostics.append(run_e11_corpus(ctx, syn_hold[:diag_n], corpus="synthetic-diag", chat=False, pooling=pool))
    diagnostics.append(run_e11_corpus(ctx, syn_hold[:diag_n], corpus="synthetic-diag", chat=True, pooling="mean"))

    natural_result = None
    plan_n = None
    if natural:
        plan_n = n_plan(ctx, len(natural), generative=False)
        nat_rows = take_suite(natural, plan_n["n_actual"], seed=ctx.seed, prefer_split="holdout")
        if len(nat_rows) < plan_n["n_actual"]:
            nat_rows = take_suite(natural, plan_n["n_actual"], seed=ctx.seed, prefer_split=None)
        natural_result = run_e11_corpus(ctx, nat_rows, corpus="xnli", chat=False, pooling=pooling)

    hold_layer = hold_result["curve"][chosen_layer]
    n_ind = len({r.get("group_id") for r in syn_hold})
    recall = hold_layer.get("ru->zh.recall@1")
    chance = 1.0 / max(len(syn_hold), 1)
    effect = (recall or 0) - chance
    status = hypothesis_status(
        n_independent=n_ind,
        suite=ctx.suite,
        effect=effect,
        ci_low=(hold_layer.get("S_l_ci") or {}).get("low"),
        minimum_effect=0.10,
        direction="greater",
    )
    payload = {
        "experiment_id": "E11v2",
        "protocol": "v2.0",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "n_plan_synthetic": plan_s,
        "n_plan_natural": plan_n,
        "chosen_layer_on_validation": chosen_layer,
        "validation": val_result,
        "synthetic_holdout": hold_result,
        "natural_xnli": natural_result,
        "diagnostics": [
            {
                "pooling": d["pooling"],
                "chat": d["chat"],
                "n": d["n"],
                "best_layer": d["best_layer_on_this_split"],
                "best_ru_zh_recall@1": d["best_ru_zh_recall@1"],
            }
            for d in diagnostics
        ],
        "hypothesis_status": status,
        "metrics": {
            "holdout_recall@1_ru_zh": recall,
            "holdout_S_l": hold_layer.get("S_l_ru_zh"),
            "holdout_S_l_ci": hold_layer.get("S_l_ci"),
            "chance_recall": chance,
            "n_independent_groups": n_ind,
        },
        "notes": "Layer chosen on synthetic validation. Holdout confirms. Synthetic SVO groups share template_id; cluster bootstrap uses group_id. Natural XNLI is reported separately. FLORES-200 was gated.",
        "provenance": ctx.provenance,
        "preliminary": ctx.suite in {"smoke", "pilot"} or not plan_s.get("confirmatory_allowed"),
    }
    ctx.store.finish_run(run_id, "done", payload["metrics"])
    save_experiment("E11v2", payload)
    return payload
