from __future__ import annotations

import time
from typing import Any

import torch

from polyglot.v2.context import ContextV2, n_plan, prompt_chat, save_experiment
from polyglot.v2.datasets import load_natural, load_synthetic, take_groups, take_suite
from polyglot.v2.generate_util import generate_text
from polyglot.v2.inference import auto_batch_size, batched, hidden_pooled, retrieval_metrics
from polyglot.v2.stats import hypothesis_status
from polyglot.tokenizer.classify import classify_text


ALPHAS = [-2, -1, -0.5, 0, 0.25, 0.5, 0.75, 1, 1.5, 2, 3]


def _encode(ctx: ContextV2, rows: list[dict[str, Any]], lang: str, pooling: str = "mean") -> torch.Tensor:
    device = ctx.loaded.device_info.device
    texts = [row["text"][lang] for row in rows]
    bs = auto_batch_size(device)
    chunks = []
    special = set()
    for batch in batched(texts, bs):
        chunks.append(hidden_pooled(ctx.loaded.model, ctx.loaded.tokenizer, batch, device, pooling=pooling, special_ids=special))
    return torch.cat(chunks, dim=0)


def mean_shift(src: torch.Tensor, dst: torch.Tensor, layer: int) -> torch.Tensor:
    return (dst[:, layer, :] - src[:, layer, :]).mean(dim=0)


def geometry(src: torch.Tensor, dst: torch.Tensor, shift: torch.Tensor, layer: int, alphas: list[float]) -> list[dict[str, Any]]:
    out = []
    base = src[:, layer, :]
    keys = dst[:, layer, :]
    for alpha in alphas:
        moved = base + alpha * shift
        metrics = retrieval_metrics(moved, keys)
        cos = torch.nn.functional.cosine_similarity(moved, keys, dim=-1).mean().item()
        out.append({"alpha": alpha, "cosine_to_target": float(cos), **metrics})
    return out


def _layer_module(model, layer: int):
    inner = getattr(model, "model", model)
    layers = getattr(inner, "layers", None)
    if layers is None:
        raise RuntimeError("cannot locate transformer layers")
    # hidden_states[0] is embeddings; residual of layer i is hidden_states[i+1]
    idx = max(0, min(len(layers) - 1, layer - 1 if layer > 0 else 0))
    return layers[idx]


def generate_with_shift(ctx: ContextV2, prompt: str, shift: torch.Tensor, layer: int, alpha: float, max_new: int) -> dict[str, Any]:
    handle = None
    module = _layer_module(ctx.loaded.model, layer)
    vec = (alpha * shift).to(device=ctx.loaded.device_info.device, dtype=next(ctx.loaded.model.parameters()).dtype)

    def hook(_mod, _inp, out):
        if isinstance(out, tuple):
            hidden = out[0]
            hidden = hidden.clone()
            hidden[:, -1, :] = hidden[:, -1, :] + vec
            return (hidden,) + out[1:]
        hidden = out.clone()
        hidden[:, -1, :] = hidden[:, -1, :] + vec
        return hidden

    handle = module.register_forward_hook(hook)
    try:
        gen = generate_text(ctx, prompt, max_new_tokens=max_new, record_steps=False)
    finally:
        if handle is not None:
            handle.remove()
    text = gen.text
    counts = {"RU": 0, "ZH": 0, "EN": 0, "OTHER": 0}
    for ch in text:
        cat = classify_text(ch)[0]
        if cat in counts:
            counts[cat] += 1
        else:
            counts["OTHER"] += 1
    total = sum(counts.values()) or 1
    shares = {k: v / total for k, v in counts.items()}
    return {"text": text, "shares": shares}


def run_e19(ctx: ContextV2) -> dict[str, Any]:
    t0 = time.perf_counter()
    synth = load_synthetic("E11_E19_parallel.jsonl")
    natural = load_natural("xnli_parallel.jsonl")
    plan = n_plan(ctx, len({r["semantic_id"] for r in synth if r.get("split") == "train"}), generative=False)
    n_groups = max(2, plan["n_actual"])
    train = take_groups(synth, n_groups, seed=ctx.seed, prefer_split="train")
    hold = take_groups(synth, n_groups, seed=ctx.seed + 3, prefer_split="holdout")
    ru_tr = _encode(ctx, train, "ru")
    zh_tr = _encode(ctx, train, "zh")
    ru_ho = _encode(ctx, hold, "ru")
    zh_ho = _encode(ctx, hold, "zh")
    n_layers = ru_tr.size(1)
    # Choose layer on train geometry alpha=1 retrieval, confirm on holdout.
    best_layer = 1
    best_score = -1.0
    train_curves = {}
    alphas = ALPHAS if ctx.device_name != "cpu" else [-1, 0, 0.5, 1, 2]
    for layer in range(n_layers):
        shift = mean_shift(ru_tr, zh_tr, layer)
        curve = geometry(ru_tr, zh_tr, shift, layer, [1.0])
        train_curves[layer] = curve[0]["recall@1"]
        if curve[0]["recall@1"] > best_score:
            best_score = curve[0]["recall@1"]
            best_layer = layer
    shift = mean_shift(ru_tr, zh_tr, best_layer)
    hold_curve = geometry(ru_ho, zh_ho, shift, best_layer, alphas)
    # Controls
    rnd = torch.randn_like(shift)
    rnd = rnd / (rnd.norm() + 1e-9) * shift.norm()
    reverse = -shift
    hold_rand = geometry(ru_ho, zh_ho, rnd, best_layer, [1.0])[0]
    hold_rev = geometry(ru_ho, zh_ho, reverse, best_layer, [1.0])[0]
    hold_zero = geometry(ru_ho, zh_ho, torch.zeros_like(shift), best_layer, [1.0])[0]
    # Independent vector from the other half of train
    mid = max(1, len(train) // 2)
    shift_b = mean_shift(ru_tr[mid:], zh_tr[mid:], best_layer)
    hold_ind = geometry(ru_ho, zh_ho, shift_b, best_layer, [1.0])[0]

    # Causal intervention on a few holdout prompts.
    causal = []
    max_new = 16 if ctx.device_name == "cpu" else 32
    for row in hold[: min(4, len(hold))]:
        prompt = f"Продолжи мысль одним-двумя предложениями: {row['text']['ru']}"
        base = generate_with_shift(ctx, prompt, shift, best_layer, 0.0, max_new)
        plus = generate_with_shift(ctx, prompt, shift, best_layer, 1.0, max_new)
        rand = generate_with_shift(ctx, prompt, rnd, best_layer, 1.0, max_new)
        causal.append({"sample_id": row["sample_id"], "base": base, "plus_shift": plus, "random": rand})

    rec1 = next(r for r in hold_curve if r["alpha"] == 1)
    effect = rec1["recall@1"] - hold_rand["recall@1"]
    status = hypothesis_status(
        n_independent=len({r.get("group_id") for r in hold}),
        suite=ctx.suite,
        effect=effect,
        ci_low=None,
        minimum_effect=0.10,
        direction="greater",
    )
    natural_geom = None
    if natural:
        nat_tr = natural[: min(len(train), len(natural))]
        nat_ho = natural[min(len(train), len(natural)) : min(len(train) + len(hold), len(natural))] or natural[: len(hold)]
        if nat_tr and nat_ho:
            n_ru = _encode(ctx, nat_tr, "ru")
            n_zh = _encode(ctx, nat_tr, "zh")
            n_shift = mean_shift(n_ru, n_zh, best_layer)
            natural_geom = geometry(_encode(ctx, nat_ho, "ru"), _encode(ctx, nat_ho, "zh"), n_shift, best_layer, [0, 1])

    zh_share_plus = sum(c["plus_shift"]["shares"]["ZH"] for c in causal) / max(len(causal), 1)
    zh_share_rand = sum(c["random"]["shares"]["ZH"] for c in causal) / max(len(causal), 1)
    payload = {
        "experiment_id": "E19",
        "protocol": "v2.0",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "n_plan": plan,
        "best_layer_train": best_layer,
        "shift_norm": float(shift.norm().item()),
        "alphas_requested": ALPHAS,
        "alphas_actual": alphas,
        "holdout_geometry": hold_curve,
        "controls": {"zero": hold_zero, "random": hold_rand, "reverse": hold_rev, "independent_split": hold_ind},
        "causal": causal,
        "natural_geometry": natural_geom,
        "hypothesis_status": status,
        "metrics": {
            "holdout_recall_alpha1": rec1["recall@1"],
            "random_recall_alpha1": hold_rand["recall@1"],
            "effect_vs_random": effect,
            "zh_share_plus": zh_share_plus,
            "zh_share_random": zh_share_rand,
        },
        "elapsed_s": time.perf_counter() - t0,
        "notes": "Shift estimated on synthetic train only. Holdout geometry uses unseen groups. Causal hook adds the vector to the last position of the chosen layer residual. Weights are not updated. classify_text is a script heuristic.",
        "provenance": ctx.provenance,
        "preliminary": True,
        "vector_preview": shift[:16].tolist(),
    }
    save_experiment("E19", payload)
    return payload
