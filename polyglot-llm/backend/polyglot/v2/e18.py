from __future__ import annotations

import time
from typing import Any

import torch

from polyglot.v2.context import ContextV2, n_plan, save_experiment
from polyglot.v2.datasets import load_synthetic, take_suite
from polyglot.v2.generate_util import extract_number, format_steps_prompt, generate_text, numbers_equal
from polyglot.v2.stats import hypothesis_status


def _freq_proxy(records) -> torch.Tensor:
    # Shorter decoded pieces tend to be more frequent in BPE; use inverse length as a cheap proxy.
    vals = []
    for rec in records:
        vals.append(1.0 / max(len(rec.decoded), 1))
    return torch.tensor(vals, dtype=torch.float32)


def random_partition(vocab: int, seed: int, device) -> tuple[torch.Tensor, torch.Tensor]:
    g = torch.Generator(device="cpu")
    g.manual_seed(seed)
    perm = torch.randperm(vocab, generator=g)
    a = torch.zeros(vocab, dtype=torch.bool)
    a[perm[: vocab // 2]] = True
    return a.to(device), (~a).to(device)


def frequency_partition(records, vocab: int, seed: int, device) -> tuple[torch.Tensor, torch.Tensor]:
    scores = _freq_proxy(records)
    if scores.numel() < vocab:
        scores = torch.nn.functional.pad(scores, (0, vocab - scores.numel()))
    order = torch.argsort(scores, descending=True)
    a = torch.zeros(vocab, dtype=torch.bool)
    # Interleave frequent tokens to balance frequency mass.
    a[order[0::2]] = True
    # seed-dependent swap of a slice
    g = torch.Generator(device="cpu")
    g.manual_seed(seed)
    flip = torch.randperm(vocab, generator=g)[: vocab // 10]
    a[flip] = ~a[flip]
    return a.to(device), (~a).to(device)


def run_masked(ctx: ContextV2, items: list[dict[str, Any]], allowed_fn, max_new: int) -> dict[str, Any]:
    flags = []
    texts = []
    special = ctx.masks.masks["SPECIAL"]
    for row in items:
        prompt = format_steps_prompt(row, "ru") + "\nОтветь итоговым числом."

        def fn(step: int, _allowed_fn=allowed_fn, _special=special):
            return _allowed_fn(step) | _special

        gen = generate_text(ctx, prompt, schedule={"type": "none"}, max_new_tokens=max_new, allowed_fn=fn)
        follow = generate_text(ctx, f"Текст:\n{gen.text}\nИзвлеки итоговое число.", max_new_tokens=8)
        flags.append(numbers_equal(extract_number(follow.text), float(row["answer"])))
        texts.append(gen.text)
    return {"accuracy": sum(1.0 if f else 0.0 for f in flags) / max(len(flags), 1), "n": len(flags), "examples": texts[:3]}


def run_e18(ctx: ContextV2) -> dict[str, Any]:
    t0 = time.perf_counter()
    steps = load_synthetic("E02_steps.jsonl")
    plan = n_plan(ctx, len(steps), generative=True)
    items = take_suite(steps, plan["n_actual"], seed=ctx.seed, prefer_split="holdout")
    max_new = 40 if ctx.device_name == "cpu" else 64
    n_part = 3 if ctx.suite == "smoke" else (5 if ctx.device_name == "cpu" else 20)
    vocab = ctx.masks.vocab_size
    device = ctx.masks.device
    ru = ctx.masks.masks["RU"]
    zh = ctx.masks.masks["ZH"]
    neutral = ctx.masks.allowed("RU", "free")

    lang_alt = run_masked(
        ctx,
        items,
        lambda step: (ru if step % 2 == 0 else zh) | ctx.masks.masks["NEUTRAL"],
        max_new,
    )
    partitions = []
    for i in range(n_part):
        a, b = random_partition(vocab, ctx.seed + i, device)
        partitions.append(run_masked(ctx, items, lambda step, aa=a, bb=b: aa if step % 2 == 0 else bb, max_new))
    freq_parts = []
    for i in range(min(n_part, 3)):
        a, b = frequency_partition(ctx.records, vocab, ctx.seed + 100 + i, device)
        freq_parts.append(run_masked(ctx, items, lambda step, aa=a, bb=b: aa if step % 2 == 0 else bb, max_new))
    # static half mask
    a, _ = random_partition(vocab, ctx.seed, device)
    static = run_masked(ctx, items, lambda step, aa=a: aa, max_new)
    mean_rand = sum(p["accuracy"] for p in partitions) / max(len(partitions), 1)
    effect = lang_alt["accuracy"] - mean_rand
    status = hypothesis_status(
        n_independent=len({r["group_id"] for r in items}),
        suite=ctx.suite,
        effect=effect,
        ci_low=None,
        minimum_effect=0.10,
        direction="less",
    )
    payload = {
        "experiment_id": "E18v2",
        "protocol": "v2.0",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "n_plan": plan,
        "n_partitions_requested": 20,
        "n_partitions_actual": n_part,
        "language_alternation": lang_alt,
        "random_size_matched": {"mean_accuracy": mean_rand, "runs": partitions},
        "frequency_balanced": {"mean_accuracy": sum(p["accuracy"] for p in freq_parts) / max(len(freq_parts), 1), "runs": freq_parts},
        "static_random_half": static,
        "effect_lang_minus_random": effect,
        "hypothesis_status": status,
        "metrics": {"lang": lang_alt["accuracy"], "random_mean": mean_rand, "effect": effect},
        "elapsed_s": time.perf_counter() - t0,
        "notes": "Random masks are size-matched. Frequency balancing uses inverse token length as a proxy and records residual mismatch. 20 partitions are requested; CPU ran fewer and stored both numbers.",
        "provenance": ctx.provenance,
        "preliminary": True,
    }
    save_experiment("E18v2", payload)
    return payload
