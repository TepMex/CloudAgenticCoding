from __future__ import annotations

import time
from typing import Any

from polyglot.v2.context import ContextV2, n_plan, save_experiment
from polyglot.v2.datasets import load_natural, load_synthetic, take_suite
from polyglot.v2.generate_util import extract_number, format_steps_prompt, generate_text, numbers_equal
from polyglot.v2.stats import hypothesis_status


SCHEDULES = [
    (1, 1),
    (2, 1),
    (3, 1),
    (4, 1),
    (6, 1),
    (8, 1),
    (1, 2),
    (1, 3),
    (1, 4),
    (1, 6),
    (1, 8),
    (4, 2),
    (8, 4),
    (16, 8),
]


def token_density(ctx: ContextV2, rows: list[dict[str, Any]], langs: tuple[str, str]) -> dict[str, float]:
    tok = ctx.loaded.tokenizer
    counts = {langs[0]: [], langs[1]: []}
    for row in rows:
        text = row.get("text") or {}
        for lang in langs:
            if lang in text:
                counts[lang].append(len(tok.encode(text[lang], add_special_tokens=False)))
    means = {lang: (sum(vals) / len(vals) if vals else float("nan")) for lang, vals in counts.items()}
    a, b = langs
    ratio = (means[a] / means[b]) if means[b] else None
    return {"mean_tokens": means, "ratio_a_over_b": ratio, "n": len(rows)}


def run_pair(ctx: ContextV2, items: list[dict[str, Any]], lang_a: str, lang_b: str, schedules: list[tuple[int, int]], max_new: int) -> list[dict[str, Any]]:
    curve = []
    for na, nb in schedules:
        flags = []
        switch_every = na + nb
        for row in items:
            prompt = format_steps_prompt(row, "ru") + "\nОтветь итоговым числом."
            schedule = {
                "type": "cyclic",
                "pattern": [{"language": lang_a, "tokens": na}, {"language": lang_b, "tokens": nb}],
                "neutral_tokens": "free",
            }
            gen = generate_text(ctx, prompt, schedule=schedule, max_new_tokens=max_new)
            follow = generate_text(ctx, f"Текст:\n{gen.text}\nИзвлеки итоговое число.", max_new_tokens=8)
            flags.append(numbers_equal(extract_number(follow.text), float(row["answer"])))
        acc = sum(1.0 if f else 0.0 for f in flags) / max(len(flags), 1)
        curve.append(
            {
                "lang_a": lang_a,
                "lang_b": lang_b,
                "block_a": na,
                "block_b": nb,
                "ratio": na / nb,
                "switch_period": switch_every,
                "accuracy": acc,
                "n": len(flags),
            }
        )
    return curve


def run_e03(ctx: ContextV2) -> dict[str, Any]:
    t0 = time.perf_counter()
    steps = load_synthetic("E02_steps.jsonl")
    parallel = load_synthetic("E11_E19_parallel.jsonl")
    natural = load_natural("xnli_parallel.jsonl")
    plan = n_plan(ctx, len(steps), generative=True)
    items = take_suite(steps, plan["n_actual"], seed=ctx.seed, prefer_split="holdout")
    dens_rows = take_suite(parallel, min(64, len(parallel)), seed=ctx.seed, prefer_split="train")
    density = {
        "synthetic_ru_zh": token_density(ctx, dens_rows, ("ru", "zh")),
        "synthetic_ru_en": token_density(ctx, dens_rows, ("ru", "en")),
        "synthetic_en_zh": token_density(ctx, dens_rows, ("en", "zh")),
    }
    if natural:
        density["xnli_ru_zh"] = token_density(ctx, natural[: min(64, len(natural))], ("ru", "zh"))
    schedules = SCHEDULES if ctx.device_name != "cpu" else [(1, 1), (2, 1), (4, 1), (1, 2), (4, 2)]
    max_new = 40 if ctx.device_name == "cpu" else 64
    heatmap_ru_zh = run_pair(ctx, items, "RU", "ZH", schedules, max_new)
    heatmap_ru_en = run_pair(ctx, items[: max(1, len(items) // 2)], "RU", "EN", schedules[:3], max_new) if ctx.device_name == "cpu" else run_pair(ctx, items, "RU", "EN", schedules, max_new)
    # Adaptive schedule from density: round ratio.
    ratio = density["synthetic_ru_zh"]["ratio_a_over_b"] or 2.0
    adapt = (max(1, int(round(ratio))), 1)
    adaptive = run_pair(ctx, items, "RU", "ZH", [adapt], max_new)
    # Same ratio different block length: 2:1 vs 4:2 vs 8:4
    same_ratio = [row for row in heatmap_ru_zh if abs(row["ratio"] - 2.0) < 1e-6 or (row["block_a"], row["block_b"]) in {(2, 1), (4, 2), (8, 4)}]
    best = max(heatmap_ru_zh, key=lambda r: r["accuracy"]) if heatmap_ru_zh else {}
    status = hypothesis_status(
        n_independent=len({r["group_id"] for r in items}),
        suite=ctx.suite,
        effect=(best.get("accuracy") or 0) - (heatmap_ru_zh[0]["accuracy"] if heatmap_ru_zh else 0),
        ci_low=None,
        minimum_effect=0.05,
        direction="greater",
    )
    payload = {
        "experiment_id": "E03v2",
        "protocol": "v2.0",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "n_plan": plan,
        "requested_schedules": SCHEDULES,
        "actual_schedules": schedules,
        "density": density,
        "heatmap_ru_zh": heatmap_ru_zh,
        "heatmap_ru_en": heatmap_ru_en,
        "adaptive": {"schedule": adapt, "result": adaptive},
        "same_ratio_different_block": same_ratio,
        "hypothesis_status": status,
        "metrics": {"best": best, "density_ratio_ru_zh": ratio},
        "elapsed_s": time.perf_counter() - t0,
        "notes": "Token ratio and switch frequency are recorded separately. CPU used a reduced schedule grid. Density is measured on parallel train sentences, not on the 10-sentence v1 sample.",
        "provenance": ctx.provenance,
        "preliminary": True,
    }
    save_experiment("E03v2", payload)
    return payload
