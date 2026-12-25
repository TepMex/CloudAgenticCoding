from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import torch
import yaml

from polyglot.analysis.layers import (
    hidden_stack,
    last_token,
    linear_cka,
    logit_lens,
    mean_pool,
    retrieval_accuracy,
)
from polyglot.benchmarks.build import cloze_items, load_suite, prepare_datasets
from polyglot.config import load_config
from polyglot.decoding.loop import generate
from polyglot.device import peak_memory_bytes, reset_peak_memory
from polyglot.experiments.prompts import chat_prompt, final_answer_prompt, task_prompt
from polyglot.masks.language import LanguageMasks, build_language_masks
from polyglot.metrics.aggregate import summarize_steps
from polyglot.metrics.score import score_item
from polyglot.metrics.stats import bootstrap_ci, mcnemar_p, paired_bootstrap_diff
from polyglot.model.loader import LoadedModel, load_model
from polyglot.paths import DATASETS, REPORTS, RESULTS, ROOT, ensure_dirs
from polyglot.schedules.engine import cyclic_pattern, parse_schedule
from polyglot.storage.db import Store
from polyglot.tokenizer.analyze import analyze_tokenizer, category_index


EXPERIMENT_IDS = [f"E{i:02d}" for i in range(19)]


@dataclass
class Context:
    cfg: dict[str, Any]
    loaded: LoadedModel
    masks: LanguageMasks
    records: list
    store: Store
    suite: str
    items: list[dict[str, Any]]
    max_new_tokens: int
    seed: int


def _n_items(cfg: dict[str, Any], suite: str) -> int:
    return int(cfg.get("suites", {}).get(suite, {}).get("n_items", 8))


def _max_tokens(cfg: dict[str, Any], suite: str) -> int:
    return int(cfg.get("suites", {}).get(suite, {}).get("max_new_tokens", 48))


def build_context(suite: str, cfg: dict[str, Any] | None = None) -> Context:
    ensure_dirs()
    cfg = cfg or load_config()
    prepare_datasets()
    loaded = load_model(cfg)
    analyzed = analyze_tokenizer(loaded.tokenizer, loaded.model_id, reuse=True)
    records = analyzed["records"]
    vocab = int(loaded.model.get_input_embeddings().weight.shape[0])
    masks = build_language_masks(records, vocab, loaded.device_info.device)
    items = load_suite(suite if suite in {"smoke", "pilot", "screening", "full", "holdout"} else "pilot")
    n = min(len(items), _n_items(cfg, suite if suite in cfg.get("suites", {}) else "pilot"))
    if suite == "smoke":
        n = min(n, 3)
    if loaded.device_info.device.type == "cpu" and suite != "smoke":
        n = min(n, 8)
    return Context(
        cfg=cfg,
        loaded=loaded,
        masks=masks,
        records=records,
        store=Store(),
        suite=suite,
        items=items[:n],
        max_new_tokens=min(_max_tokens(cfg, suite if suite in cfg.get("suites", {}) else "pilot"), 40 if loaded.device_info.device.type == "cpu" else 10**9),
        seed=int(cfg.get("sampling", {}).get("seed", 42)),
    )


def _prompt(ctx: Context, item: dict[str, Any], lang: str, extra: str = "", thinking: bool = False) -> str:
    return chat_prompt(ctx.loaded.tokenizer, task_prompt(item, lang, extra=extra), enable_thinking=thinking)


def _run_one(
    ctx: Context,
    *,
    experiment_id: str,
    run_id: str,
    item: dict[str, Any],
    lang: str,
    schedule_data: dict[str, Any],
    mask_mode: str = "hard",
    soft_lambda: float = 0.0,
    temperature: float = 0.0,
    thinking: bool = False,
    two_phase: bool = True,
    extra: str = "",
    allowed_override=None,
) -> dict[str, Any]:
    sample_key = f"{item['id']}:{lang}:{json.dumps(schedule_data, sort_keys=True)}:{mask_mode}:{soft_lambda}:{temperature}"
    if ctx.store.sample_done(run_id, sample_key):
        saved = [row for row in ctx.store.load_samples(run_id) if row.get("sample_key") == sample_key]
        if saved:
            return saved[0]
    schedule = parse_schedule(schedule_data)
    prompt = _prompt(ctx, item, lang, extra=extra, thinking=thinking)
    t0 = time.perf_counter()
    gen = generate(
        ctx.loaded.model,
        ctx.loaded.tokenizer,
        prompt,
        schedule,
        ctx.masks,
        max_new_tokens=ctx.max_new_tokens,
        temperature=temperature,
        mask_mode=mask_mode,
        soft_lambda=soft_lambda,
        seed=ctx.seed,
        experiment_id=experiment_id,
        run_id=run_id,
        sample_id=item["id"],
        allowed_override=allowed_override,
        record_steps=True,
        top_alt=5,
    )
    answer_text = gen.text
    phase2 = None
    if two_phase and item.get("answer_type") != "open":
        follow = chat_prompt(
            ctx.loaded.tokenizer,
            final_answer_prompt(item, lang, gen.text),
            enable_thinking=False,
        )
        phase2 = generate(
            ctx.loaded.model,
            ctx.loaded.tokenizer,
            follow,
            parse_schedule({"type": "none"}),
            ctx.masks,
            max_new_tokens=16,
            temperature=0.0,
            seed=ctx.seed,
            experiment_id=experiment_id,
            run_id=run_id,
            sample_id=item["id"],
            record_steps=False,
            top_alt=0,
        )
        answer_text = phase2.text
    scored = score_item(item, answer_text)
    summary = summarize_steps(gen.steps, gen.token_ids)
    payload = {
        "sample_key": sample_key,
        "sample_id": item["id"],
        "category": item["category"],
        "lang": lang,
        "text": gen.text,
        "answer_text": answer_text,
        "correct": scored["correct"],
        "prediction": scored["prediction"],
        "gold": scored["gold"],
        "stopped_reason": gen.stopped_reason,
        "tokens_per_second": gen.tokens_per_second,
        "elapsed_s": time.perf_counter() - t0,
        "summary": summary,
        "n_tokens": len(gen.token_ids),
        "steps_preview": gen.steps,
        "phase2": None if phase2 is None else phase2.text,
    }
    ctx.store.save_sample(run_id, sample_key, payload, gen.steps)
    return payload


def _accuracy(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [row for row in rows if row.get("correct") is not None]
    if not scored:
        return {"n": 0, "accuracy": None, "ci": None}
    vals = [1.0 if row["correct"] else 0.0 for row in scored]
    return {"n": len(vals), "accuracy": sum(vals) / len(vals), "ci": bootstrap_ci(vals, n_boot=400, seed=1)}


def _mean(rows: list[dict[str, Any]], path: str) -> float | None:
    vals = []
    for row in rows:
        cur: Any = row
        for part in path.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if isinstance(cur, (int, float)):
            vals.append(float(cur))
    return sum(vals) / len(vals) if vals else None


def _json_safe(value: Any) -> Any:
    if isinstance(value, float) and (value != value or value in {float("inf"), float("-inf")}):
        return None
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def _save_experiment(exp_id: str, payload: dict[str, Any]) -> None:
    ensure_dirs()
    path = RESULTS / "experiments" / f"{exp_id}.json"
    path.write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        f"# {exp_id}",
        "",
        f"Статус гипотезы: {payload.get('hypothesis_status')}",
        f"Модель: {payload.get('model_id')}",
        f"Выборка: {payload.get('suite')}",
        "",
        "```json",
        json.dumps(payload.get("metrics"), ensure_ascii=False, indent=2),
        "```",
        "",
        payload.get("notes") or "",
        "",
    ]
    for ex in (payload.get("examples") or [])[:8]:
        lines.append(f"## item {ex.get('sample_id')} / {ex.get('condition')}")
        lines.append("")
        lines.append(ex.get("text") or "")
        lines.append("")
    (REPORTS / f"{exp_id}.md").write_text("\n".join(lines), encoding="utf-8")


def _status_from_n(n: int, verdict: str) -> str:
    if n < 8 and verdict == "SUPPORTED":
        return "INCONCLUSIVE"
    return verdict


def run_e00(ctx: Context) -> dict[str, Any]:
    metrics = {}
    examples = []
    by_lang = {}
    for lang in ("ru", "zh", "en"):
        run_id = f"E00-{ctx.suite}-{lang}"
        ctx.store.start_run(run_id, "E00", ctx.suite, lang, ctx.seed, ctx.loaded.model_id)
        rows = [
            _run_one(ctx, experiment_id="E00", run_id=run_id, item=item, lang=lang, schedule_data={"type": "none"})
            for item in ctx.items
        ]
        acc = _accuracy(rows)
        by_lang[lang] = rows
        metrics[lang] = {
            "accuracy": acc,
            "mean_tokens": _mean(rows, "n_tokens"),
            "tokens_per_second": _mean(rows, "tokens_per_second"),
            "entropy": _mean(rows, "summary.mean_entropy_before"),
            "switches": _mean(rows, "summary.spontaneous_switches"),
            "shares": rows[0]["summary"]["language_shares"] if rows else {},
        }
        ctx.store.finish_run(run_id, "done", metrics[lang])
        if rows:
            examples.append({"condition": lang, "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    accs = {lang: (metrics[lang]["accuracy"]["accuracy"] or 0) for lang in metrics}
    delta = max(accs.values()) - min(accs.values()) if accs else 0
    n = min(metrics[lang]["accuracy"]["n"] for lang in metrics)
    if n < 8:
        status = "INCONCLUSIVE"
    elif delta >= 0.10:
        status = "SUPPORTED"
    elif delta >= 0.05:
        status = "PARTIALLY_SUPPORTED"
    else:
        status = "NOT_SUPPORTED"
    payload = {
        "experiment_id": "E00",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": ["ru", "zh", "en"],
        "metrics": metrics,
        "hypothesis_status": status,
        "examples": examples,
        "notes": "Baseline unconstrained generation. Language labels of outputs are script approximations.",
        "baseline_accuracy": accs,
    }
    _save_experiment("E00", payload)
    return payload


def run_e01(ctx: Context) -> dict[str, Any]:
    metrics = {}
    examples = []
    pairs = [(p, g) for p in ("ru", "zh", "en") for g in ("RU", "ZH", "EN")]
    # CPU budget: keep all 9 combinations but on the current item slice.
    for prompt_lang, gen_lang in pairs:
        cond = f"{prompt_lang}->{gen_lang}"
        run_id = f"E01-{ctx.suite}-{cond}"
        ctx.store.start_run(run_id, "E01", ctx.suite, cond, ctx.seed, ctx.loaded.model_id)
        schedule = {"type": "monolingual", "pattern": [{"language": gen_lang, "tokens": 1}], "neutral_tokens": "free"}
        rows = [
            _run_one(ctx, experiment_id="E01", run_id=run_id, item=item, lang=prompt_lang, schedule_data=schedule)
            for item in ctx.items
        ]
        metrics[cond] = {"accuracy": _accuracy(rows), "compliance": _mean(rows, "summary.compliance")}
        ctx.store.finish_run(run_id, "done", metrics[cond])
        if rows:
            examples.append({"condition": cond, "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    matched = [metrics[f"{p}->{p.upper()}"]["accuracy"]["accuracy"] or 0 for p in ("ru", "zh", "en")]
    mismatched = [
        metrics[f"{p}->{g}"]["accuracy"]["accuracy"] or 0
        for p in ("ru", "zh", "en")
        for g in ("RU", "ZH", "EN")
        if p.upper() != g
    ]
    gap = (sum(matched) / len(matched)) - (sum(mismatched) / len(mismatched))
    n = metrics["ru->RU"]["accuracy"]["n"]
    status = "INCONCLUSIVE" if n < 8 else ("SUPPORTED" if gap >= 0.10 else "PARTIALLY_SUPPORTED" if gap >= 0.05 else "NOT_SUPPORTED")
    payload = {
        "experiment_id": "E01",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": [f"{p}->{g}" for p, g in pairs],
        "metrics": metrics,
        "hypothesis_status": status,
        "examples": examples,
        "notes": f"Matched minus mismatched accuracy gap = {gap:.3f}. Explicit prompt-language instructions were not exhaustively crossed on CPU.",
        "gap": gap,
    }
    _save_experiment("E01", payload)
    return payload


def _cycle_condition(langs: list[str], block: int, neutral: str = "free") -> dict[str, Any]:
    return {"type": "cyclic", "pattern": cyclic_pattern(langs, block), "neutral_tokens": neutral, "unit": "token"}


def run_e02(ctx: Context) -> dict[str, Any]:
    pairs = [("RU", "ZH"), ("ZH", "RU"), ("RU", "EN"), ("EN", "RU"), ("EN", "ZH"), ("ZH", "EN")]
    neutrals = ["strict", "free", "counted"] if ctx.suite != "smoke" else ["free"]
    if ctx.loaded.device_info.device.type == "cpu" and ctx.suite != "smoke":
        pairs = [("RU", "ZH"), ("RU", "EN"), ("EN", "ZH")]
        neutrals = ["free", "strict"]
    metrics = {}
    examples = []
    baseline = _load_baseline()
    for a, b in pairs:
        for neutral in neutrals:
            cond = f"{a}-{b}-{neutral}"
            run_id = f"E02-{ctx.suite}-{cond}"
            ctx.store.start_run(run_id, "E02", ctx.suite, cond, ctx.seed, ctx.loaded.model_id)
            rows = [
                _run_one(
                    ctx,
                    experiment_id="E02",
                    run_id=run_id,
                    item=item,
                    lang=a.lower(),
                    schedule_data=_cycle_condition([a, b], 1, neutral),
                )
                for item in ctx.items
            ]
            acc = _accuracy(rows)
            metrics[cond] = {
                "accuracy": acc,
                "compliance": _mean(rows, "summary.compliance"),
                "repetition": _mean(rows, "summary.repetition_rate"),
                "single_char_proxy": _mean(rows, "summary.distinct_1"),
            }
            ctx.store.finish_run(run_id, "done", metrics[cond])
            ranked = sorted(rows, key=lambda r: (r.get("summary") or {}).get("repetition_rate") or 0)
            if ranked:
                examples.append({"condition": cond + "/low-rep", "sample_id": ranked[0]["sample_id"], "text": ranked[0]["text"]})
                examples.append({"condition": cond + "/high-rep", "sample_id": ranked[-1]["sample_id"], "text": ranked[-1]["text"]})
            correct_nonsense = [r for r in rows if r.get("correct") and ((r.get("summary") or {}).get("repetition_rate") or 0) > 0.2]
            wrong_fluent = [r for r in rows if r.get("correct") is False and ((r.get("summary") or {}).get("repetition_rate") or 0) < 0.05]
            if correct_nonsense:
                examples.append({"condition": cond + "/correct-but-loopy", "sample_id": correct_nonsense[0]["sample_id"], "text": correct_nonsense[0]["text"]})
            if wrong_fluent:
                examples.append({"condition": cond + "/wrong-but-smooth", "sample_id": wrong_fluent[0]["sample_id"], "text": wrong_fluent[0]["text"]})
    rel = []
    for cond, block in metrics.items():
        lang = cond.split("-")[0].lower()
        base = (baseline.get(lang) if baseline else None) or 0
        acc = block["accuracy"]["accuracy"]
        if acc is not None and base:
            rel.append(acc / base)
    mean_rel = sum(rel) / len(rel) if rel else None
    n = next(iter(metrics.values()))["accuracy"]["n"] if metrics else 0
    if n < 8 or mean_rel is None:
        status = "INCONCLUSIVE"
    elif mean_rel >= 0.50:
        status = "SUPPORTED"
    elif mean_rel >= 0.25:
        status = "PARTIALLY_SUPPORTED"
    else:
        status = "NOT_SUPPORTED"
    payload = {
        "experiment_id": "E02",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": list(metrics),
        "metrics": metrics,
        "hypothesis_status": status,
        "examples": examples[:12],
        "notes": f"Mean relative accuracy vs E00 = {mean_rel}. CPU runs used a reduced pair/neutral grid.",
        "mean_relative_accuracy": mean_rel,
    }
    _save_experiment("E02", payload)
    return payload


def run_e03(ctx: Context) -> dict[str, Any]:
    blocks = [1, 2, 4, 8, 16] if ctx.loaded.device_info.device.type == "cpu" else [1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 128]
    metrics = {}
    examples = []
    baseline = _load_baseline()
    base = baseline.get("ru") if baseline else None
    curve = []
    for block in blocks:
        cond = f"RU-ZH-block{block}"
        run_id = f"E03-{ctx.suite}-{cond}"
        ctx.store.start_run(run_id, "E03", ctx.suite, cond, ctx.seed, ctx.loaded.model_id)
        rows = [
            _run_one(ctx, experiment_id="E03", run_id=run_id, item=item, lang="ru", schedule_data=_cycle_condition(["RU", "ZH"], block))
            for item in ctx.items
        ]
        acc = _accuracy(rows)["accuracy"]
        metrics[cond] = {"accuracy": _accuracy(rows), "block": block, "compliance": _mean(rows, "summary.compliance")}
        curve.append({"block": block, "accuracy": acc, "relative": (acc / base) if acc is not None and base else None})
        ctx.store.finish_run(run_id, "done", metrics[cond])
        if rows:
            examples.append({"condition": cond, "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    thresholds = {}
    for thr in (0.50, 0.75, 0.90, 0.95):
        hit = next((row["block"] for row in curve if row["relative"] is not None and row["relative"] >= thr), None)
        thresholds[str(thr)] = hit if hit is not None else "not_reached"
    n = metrics[next(iter(metrics))]["accuracy"]["n"] if metrics else 0
    reached90 = thresholds["0.9"] != "not_reached"
    status = "INCONCLUSIVE" if n < 8 else ("SUPPORTED" if reached90 else "PARTIALLY_SUPPORTED" if thresholds["0.75"] != "not_reached" else "NOT_SUPPORTED")
    payload = {
        "experiment_id": "E03",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": list(metrics),
        "metrics": {"curve": curve, "thresholds": thresholds, "by_condition": metrics},
        "hypothesis_status": status,
        "examples": examples,
        "notes": "Block lengths were reduced on CPU. Character/word normalization is reported from tokenizer stats, not as a substitute for token blocks.",
    }
    _save_experiment("E03", payload)
    return payload


def run_e04(ctx: Context) -> dict[str, Any]:
    perms = [("RU", "ZH", "EN"), ("RU", "EN", "ZH"), ("ZH", "RU", "EN")]
    if ctx.loaded.device_info.device.type != "cpu":
        perms = [
            ("RU", "ZH", "EN"),
            ("RU", "EN", "ZH"),
            ("ZH", "RU", "EN"),
            ("ZH", "EN", "RU"),
            ("EN", "RU", "ZH"),
            ("EN", "ZH", "RU"),
        ]
    blocks = [1, 4] if ctx.loaded.device_info.device.type == "cpu" else [1, 2, 4, 8, 16, 32]
    metrics = {}
    examples = []
    for perm in perms:
        for block in blocks:
            cond = f"{''.join(perm)}-b{block}"
            run_id = f"E04-{ctx.suite}-{cond}"
            ctx.store.start_run(run_id, "E04", ctx.suite, cond, ctx.seed, ctx.loaded.model_id)
            rows = [
                _run_one(ctx, experiment_id="E04", run_id=run_id, item=item, lang=perm[0].lower(), schedule_data=_cycle_condition(list(perm), block))
                for item in ctx.items
            ]
            metrics[cond] = {"accuracy": _accuracy(rows), "compliance": _mean(rows, "summary.compliance")}
            ctx.store.finish_run(run_id, "done", metrics[cond])
            if rows:
                examples.append({"condition": cond, "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    payload = {
        "experiment_id": "E04",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": list(metrics),
        "metrics": metrics,
        "hypothesis_status": "INCONCLUSIVE",
        "examples": examples[:8],
        "notes": "Three-language permutations were measured. Formal support requires comparison with E02/E03 at matched switch rates and n>=8.",
    }
    n = next(iter(metrics.values()))["accuracy"]["n"] if metrics else 0
    if n >= 8:
        payload["hypothesis_status"] = "INCONCLUSIVE"
    _save_experiment("E04", payload)
    return payload


def run_e05(ctx: Context) -> dict[str, Any]:
    conditions = {
        "cyclic": _cycle_condition(["RU", "ZH"], 1),
        "random": {"type": "random", "languages": ["RU", "ZH"], "pattern": [{"language": "RU", "tokens": 1}], "neutral_tokens": "free", "seed": 42},
        "prob_0.5": {"type": "probabilistic", "languages": ["RU", "ZH"], "switch_prob": 0.5, "pattern": [{"language": "RU", "tokens": 1}], "neutral_tokens": "free", "seed": 42},
        "matched_random": {"type": "matched_random", "languages": ["RU", "ZH"], "pattern": [{"language": "RU", "tokens": 1}], "neutral_tokens": "free", "seed": 7},
    }
    metrics = {}
    examples = []
    for cond, schedule in conditions.items():
        run_id = f"E05-{ctx.suite}-{cond}"
        ctx.store.start_run(run_id, "E05", ctx.suite, cond, ctx.seed, ctx.loaded.model_id)
        rows = [_run_one(ctx, experiment_id="E05", run_id=run_id, item=item, lang="ru", schedule_data=schedule) for item in ctx.items]
        metrics[cond] = {"accuracy": _accuracy(rows), "cost": _mean(rows, "summary.mean_constraint_cost"), "compliance": _mean(rows, "summary.compliance")}
        ctx.store.finish_run(run_id, "done", metrics[cond])
        if rows:
            examples.append({"condition": cond, "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    cyc = metrics["cyclic"]["accuracy"]["accuracy"] or 0
    rnd = metrics["matched_random"]["accuracy"]["accuracy"] or 0
    n = metrics["cyclic"]["accuracy"]["n"]
    status = "INCONCLUSIVE" if n < 8 else ("SUPPORTED" if cyc - rnd >= 0.05 else "NOT_SUPPORTED")
    payload = {
        "experiment_id": "E05",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": list(conditions),
        "metrics": metrics,
        "hypothesis_status": status,
        "examples": examples,
        "notes": "Full switch-probability grid and multi-seed replication are reserved for GPU overnight runs.",
    }
    _save_experiment("E05", payload)
    return payload


def run_e06(ctx: Context) -> dict[str, Any]:
    units = ["token", "word", "sentence"]
    metrics = {}
    examples = []
    for unit in units:
        schedule = {"type": "cyclic", "pattern": cyclic_pattern(["RU", "ZH"], 1 if unit == "token" else 1), "neutral_tokens": "free", "unit": unit}
        run_id = f"E06-{ctx.suite}-{unit}"
        ctx.store.start_run(run_id, "E06", ctx.suite, unit, ctx.seed, ctx.loaded.model_id)
        rows = [_run_one(ctx, experiment_id="E06", run_id=run_id, item=item, lang="ru", schedule_data=schedule) for item in ctx.items]
        metrics[unit] = {"accuracy": _accuracy(rows), "compliance": _mean(rows, "summary.compliance")}
        ctx.store.finish_run(run_id, "done", metrics[unit])
        if rows:
            examples.append({"condition": unit, "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    tok = metrics["token"]["accuracy"]["accuracy"] or 0
    word = metrics["word"]["accuracy"]["accuracy"] or 0
    n = metrics["token"]["accuracy"]["n"]
    status = "INCONCLUSIVE" if n < 8 else ("SUPPORTED" if word - tok >= 0.05 else "NOT_SUPPORTED")
    payload = {
        "experiment_id": "E06",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": units,
        "metrics": metrics,
        "hypothesis_status": status,
        "examples": examples,
        "notes": "Word/sentence boundaries are heuristic and were checked only through generated token categories.",
    }
    _save_experiment("E06", payload)
    return payload


def run_e07(ctx: Context) -> dict[str, Any]:
    lambdas = [0, 1, 2, 4, 8] if ctx.loaded.device_info.device.type == "cpu" else [0, 0.5, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 30]
    metrics = {}
    examples = []
    curve = []
    for lam in lambdas:
        schedule = {"type": "monolingual", "pattern": [{"language": "ZH", "tokens": 1}], "neutral_tokens": "free"}
        run_id = f"E07-{ctx.suite}-lam{lam}"
        ctx.store.start_run(run_id, "E07", ctx.suite, str(lam), ctx.seed, ctx.loaded.model_id)
        rows = [
            _run_one(
                ctx,
                experiment_id="E07",
                run_id=run_id,
                item=item,
                lang="ru",
                schedule_data=schedule,
                mask_mode="soft",
                soft_lambda=float(lam),
            )
            for item in ctx.items
        ]
        zh_share = _mean(rows, "summary.language_shares.ZH")
        acc = _accuracy(rows)
        metrics[str(lam)] = {"accuracy": acc, "zh_share": zh_share, "repetition": _mean(rows, "summary.repetition_rate"), "mean_tokens": _mean(rows, "n_tokens")}
        curve.append({"lambda": lam, "accuracy": acc["accuracy"], "zh_share": zh_share})
        ctx.store.finish_run(run_id, "done", metrics[str(lam)])
        if rows:
            examples.append({"condition": f"lambda={lam}", "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    base_acc = metrics["0"]["accuracy"]["accuracy"] or 0
    good = [row for row in curve if (row["zh_share"] or 0) >= 0.20 and (row["accuracy"] or 0) >= 0.90 * base_acc]
    n = metrics["0"]["accuracy"]["n"]
    status = "INCONCLUSIVE" if n < 8 else ("SUPPORTED" if good else "NOT_SUPPORTED")
    payload = {
        "experiment_id": "E07",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": [str(x) for x in lambdas],
        "metrics": {"curve": curve, "by_lambda": metrics},
        "hypothesis_status": status,
        "examples": examples,
        "notes": "Constant Chinese bonus on Russian prompts. Alternating/increasing/decreasing bonuses remain for GPU follow-up.",
    }
    _save_experiment("E07", payload)
    return payload


def run_e08(ctx: Context) -> dict[str, Any]:
    disable_points = [8, 16] if ctx.suite == "smoke" else [8, 16, 32]
    metrics = {}
    examples = []
    series = []
    for point in disable_points:
        schedule = {
            "type": "cyclic",
            "pattern": cyclic_pattern(["RU", "ZH"], 1),
            "neutral_tokens": "free",
            "disable_after": point,
        }
        run_id = f"E08-{ctx.suite}-off{point}"
        ctx.store.start_run(run_id, "E08", ctx.suite, str(point), ctx.seed, ctx.loaded.model_id)
        rows = []
        for item in ctx.items:
            row = _run_one(ctx, experiment_id="E08", run_id=run_id, item=item, lang="ru", schedule_data=schedule, two_phase=False)
            rows.append(row)
            costs = [s.get("constraint_cost") for s in row.get("steps_preview") or [] if s.get("constraint_cost") is not None]
            series.append({"sample_id": item["id"], "disable_after": point, "preview_costs": costs})
        metrics[str(point)] = {
            "accuracy": _accuracy(rows),
            "cost": _mean(rows, "summary.mean_constraint_cost"),
            "compliance": _mean(rows, "summary.compliance"),
        }
        ctx.store.finish_run(run_id, "done", metrics[str(point)])
        if rows:
            examples.append({"condition": f"disable_after={point}", "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    payload = {
        "experiment_id": "E08",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": [str(x) for x in disable_points],
        "metrics": {"by_disable": metrics, "cost_preview": series[:12]},
        "hypothesis_status": "INCONCLUSIVE",
        "examples": examples,
        "notes": "Constraint-cost traces were recorded. Persistence after mask removal needs the shuffled-order control before SUPPORTED can be assigned. Cost decline alone is not treated as pattern recognition.",
    }
    _save_experiment("E08", payload)
    return payload


def run_e09(ctx: Context) -> dict[str, Any]:
    cloze = cloze_items()
    n = 12 if ctx.suite == "smoke" else (40 if ctx.loaded.device_info.device.type == "cpu" else 120)
    cloze = cloze[:n]
    rows = []
    tokenizer = ctx.loaded.tokenizer
    model = ctx.loaded.model
    device = ctx.loaded.device_info.device
    gold_ranks = []
    top5 = 0
    shuffled_top5 = 0
    for item in cloze:
        prompt = chat_prompt(tokenizer, item["prompts"]["ru"], enable_thinking=False)
        encoded = tokenizer(prompt, return_tensors="pt")
        input_ids = encoded["input_ids"].to(device)
        with torch.inference_mode():
            logits = model(input_ids=input_ids, use_cache=False).logits[0, -1, :].float()
        probs = torch.softmax(logits[: ctx.masks.vocab_size], dim=-1)
        gold_ids = {}
        ranks = {}
        tops = {}
        for lang, key in (("RU", "ru"), ("ZH", "zh"), ("EN", "en")):
            gold_text = item["gold"][key]
            ids = tokenizer.encode(gold_text, add_special_tokens=False)
            gold_ids[lang] = ids
            mask = ctx.masks.masks[lang]
            work = probs.clone()
            work = work.masked_fill(~mask, 0)
            top_ids = torch.topk(work, min(10, int(mask.sum().item()) or 1)).indices.tolist()
            tops[lang] = top_ids[:5]
            if ids:
                rank = int((probs > probs[ids[0]]).sum().item()) + 1
                ranks[lang] = rank
                gold_ranks.append(rank)
        # Agreement: gold ZH/EN appear in top-5 of that language.
        hit = 0
        for lang, key in (("ZH", "zh"), ("EN", "en")):
            ids = gold_ids[lang]
            if ids and ids[0] in tops[lang]:
                hit += 1
        if hit:
            top5 += 1
        # Shuffled baseline: compare against a different concept's gold.
        other = cloze[(item["id"] + 3) % len(cloze)]
        shuf_hit = 0
        for lang, key in (("ZH", "zh"), ("EN", "en")):
            ids = tokenizer.encode(other["gold"][key], add_special_tokens=False)
            if ids and ids[0] in tops[lang]:
                shuf_hit += 1
        if shuf_hit:
            shuffled_top5 += 1
        decoded_tops = {
            lang: [tokenizer.decode([tid]) for tid in ids]
            for lang, ids in tops.items()
        }
        rows.append({"id": item["id"], "ranks": ranks, "tops": tops, "top_text": decoded_tops, "gold": item["gold"]})
    metrics = {
        "n": len(rows),
        "top5_gold_crosslingual_rate": top5 / max(len(rows), 1),
        "shuffled_top5_rate": shuffled_top5 / max(len(rows), 1),
        "mean_gold_rank": sum(gold_ranks) / max(len(gold_ranks), 1),
    }
    delta = metrics["top5_gold_crosslingual_rate"] - metrics["shuffled_top5_rate"]
    status = "INCONCLUSIVE" if len(rows) < 8 else ("SUPPORTED" if delta >= 0.15 else "PARTIALLY_SUPPORTED" if delta > 0 else "NOT_SUPPORTED")
    payload = {
        "experiment_id": "E09",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": ["parallel-top-k"],
        "metrics": metrics,
        "hypothesis_status": status,
        "examples": rows[:8],
        "notes": "One logit distribution was reused. Only the actually selected token would be fed back; this probe does not change model state. Frequency baseline is approximated by shuffled concepts.",
    }
    _save_experiment("E09", payload)
    return payload


def run_e10(ctx: Context) -> dict[str, Any]:
    prompt = chat_prompt(ctx.loaded.tokenizer, "Животное, которое мяукает, — это", enable_thinking=False)
    tokenizer = ctx.loaded.tokenizer
    branches = {"RU": " кошка", "ZH": "猫", "EN": " cat", "synonym": " кот", "near": " собака", "far": " вода", "random": " x"}
    horizons = [1, 2, 4, 8]
    results = {}
    base_ids = tokenizer(prompt, return_tensors="pt")["input_ids"]
    for name, piece in branches.items():
        cont = {}
        for h in horizons:
            text_prompt = prompt + piece
            gen = generate(
                ctx.loaded.model,
                tokenizer,
                text_prompt,
                parse_schedule({"type": "none"}),
                ctx.masks,
                max_new_tokens=h,
                temperature=0.0,
                record_steps=False,
                top_alt=0,
            )
            cont[str(h)] = gen.text
        results[name] = cont
    # Hidden similarity at horizon 0 after injecting the branch token.
    device = ctx.loaded.device_info.device
    vecs = {}
    for name, piece in branches.items():
        ids = tokenizer(prompt + piece, return_tensors="pt")["input_ids"].to(device)
        with torch.inference_mode():
            out = ctx.loaded.model(input_ids=ids, output_hidden_states=True, use_cache=True)
        vecs[name] = out.hidden_states[-1][0, -1, :].float()
        # Independence check: cache object exists and differs by branch because prefixes differ.
        results[name]["cache_seq"] = int(ids.size(1))
    def cos(a, b):
        return float(torch.nn.functional.cosine_similarity(vecs[a], vecs[b], dim=0).item())
    metrics = {
        "cos_ru_zh": cos("RU", "ZH"),
        "cos_ru_en": cos("RU", "EN"),
        "cos_ru_syn": cos("RU", "synonym"),
        "cos_ru_far": cos("RU", "far"),
        "cos_ru_rand": cos("RU", "random"),
        "continuations": results,
        "prompt_len": int(base_ids.size(1)),
    }
    eq = (metrics["cos_ru_zh"] + metrics["cos_ru_en"]) / 2
    status = "SUPPORTED" if eq > metrics["cos_ru_far"] and eq > metrics["cos_ru_rand"] else "NOT_SUPPORTED"
    if ctx.suite == "smoke":
        status = "INCONCLUSIVE"
    payload = {
        "experiment_id": "E10",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": list(branches),
        "metrics": metrics,
        "hypothesis_status": status,
        "examples": [{"condition": k, "sample_id": 0, "text": json.dumps(v, ensure_ascii=False)} for k, v in results.items()],
        "notes": "Each branch starts from its own prefix, so KV-cache is independent. Horizons above 8 were skipped on the current budget.",
    }
    _save_experiment("E10", payload)
    return payload


def run_e11(ctx: Context) -> dict[str, Any]:
    raw_pairs = json.loads((DATASETS / "parallel_sentences.json").read_text(encoding="utf-8"))
    pairs = {
        "ru": raw_pairs.get("ru") or raw_pairs.get("RU") or [],
        "zh": raw_pairs.get("zh") or raw_pairs.get("ZH") or [],
        "en": raw_pairs.get("en") or raw_pairs.get("EN") or [],
    }
    n = min(6, len(pairs["ru"]))
    device = ctx.loaded.device_info.device
    ru_layers = []
    zh_layers = []
    en_layers = []
    n_layers = None
    for i in range(n):
        ru = last_token(hidden_stack(ctx.loaded.model, ctx.loaded.tokenizer, pairs["ru"][i], device))
        zh = last_token(hidden_stack(ctx.loaded.model, ctx.loaded.tokenizer, pairs["zh"][i], device))
        en = last_token(hidden_stack(ctx.loaded.model, ctx.loaded.tokenizer, pairs["en"][i], device))
        ru_layers.append(ru)
        zh_layers.append(zh)
        en_layers.append(en)
        n_layers = ru.size(0)
    ru_t = torch.stack(ru_layers, dim=1)  # [layers, n, dim]
    zh_t = torch.stack(zh_layers, dim=1)
    en_t = torch.stack(en_layers, dim=1)
    curve = []
    for layer in range(n_layers or 0):
        curve.append(
            {
                "layer": layer,
                "cka_ru_zh": linear_cka(ru_t[layer], zh_t[layer]),
                "cka_ru_en": linear_cka(ru_t[layer], en_t[layer]),
                "retrieval_ru_zh": retrieval_accuracy(ru_t[layer], zh_t[layer]),
                "retrieval_ru_en": retrieval_accuracy(ru_t[layer], en_t[layer]),
            }
        )
    mid = curve[len(curve) // 2] if curve else {}
    first = curve[0] if curve else {}
    last = curve[-1] if curve else {}
    mid_score = ((mid.get("retrieval_ru_zh") or 0) + (mid.get("retrieval_ru_en") or 0)) / 2
    edge = (
        ((first.get("retrieval_ru_zh") or 0) + (first.get("retrieval_ru_en") or 0)) / 2
        + ((last.get("retrieval_ru_zh") or 0) + (last.get("retrieval_ru_en") or 0)) / 2
    ) / 2
    status = "INCONCLUSIVE" if n < 8 else ("SUPPORTED" if mid_score > edge else "NOT_SUPPORTED")
    # Logit lens on last sentence, selected layers.
    lens = {}
    sample_states = hidden_stack(ctx.loaded.model, ctx.loaded.tokenizer, pairs["ru"][0], device)
    for layer in sorted({0, (n_layers or 1) // 2, (n_layers or 1) - 1}):
        lens[str(layer)] = logit_lens(ctx.loaded.model, ctx.loaded.tokenizer, sample_states[layer, -1, :], ctx.masks, top_k=5)
    payload = {
        "experiment_id": "E11",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": ["parallel-hidden"],
        "metrics": {"n_sentences": n, "n_layers": n_layers, "curve": curve, "logit_lens": lens},
        "hypothesis_status": status,
        "examples": [{"condition": "lens-mid", "sample_id": 0, "text": json.dumps(lens, ensure_ascii=False)[:500]}],
        "notes": "Cosine/CKA/retrieval are not sufficient evidence of a universal internal language. Linear language classifier was not trained on this budget.",
    }
    _save_experiment("E11", payload)
    return payload


def run_e12(ctx: Context) -> dict[str, Any]:
    topics = ctx.items[: min(len(ctx.items), 6)]
    texts = []
    for item in topics:
        row = _run_one(
            ctx,
            experiment_id="E12",
            run_id=f"E12-{ctx.suite}-mix",
            item=item,
            lang="ru",
            schedule_data=_cycle_condition(["RU", "ZH"], 1),
            two_phase=False,
        )
        texts.append(row)
    # Script-level functional split: share of RU/ZH among content-like tokens.
    ru_nounish = zh_nounish = ru_other = zh_other = 0
    for row in texts:
        for step in row.get("steps_preview") or []:
            lang = step.get("selected_language")
            text = step.get("selected_text") or ""
            nounish = text[:1].isupper() or any("\u4e00" <= ch <= "\u9fff" for ch in text)
            if lang == "RU" and nounish:
                ru_nounish += 1
            elif lang == "RU":
                ru_other += 1
            elif lang == "ZH" and nounish:
                zh_nounish += 1
            elif lang == "ZH":
                zh_other += 1
    payload = {
        "experiment_id": "E12",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": ["RU-ZH-token"],
        "metrics": {
            "n_texts": len(texts),
            "mean_repetition": _mean(texts, "summary.repetition_rate"),
            "mean_distinct_2": _mean(texts, "summary.distinct_2"),
            "script_counts": {"ru_nounish": ru_nounish, "zh_nounish": zh_nounish, "ru_other": ru_other, "zh_other": zh_other},
        },
        "hypothesis_status": "INCONCLUSIVE",
        "examples": [{"condition": "mixed", "sample_id": r["sample_id"], "text": r["text"]} for r in texts[:6]],
        "notes": "Standard POS taggers are unreliable on mixed script. Counts above are script heuristics, not a full I(Language;POS) estimate. Manual inspection of examples is required.",
    }
    _save_experiment("E12", payload)
    return payload


def run_e13(ctx: Context) -> dict[str, Any]:
    hsk = json.loads((DATASETS / "hsk_mini.json").read_text(encoding="utf-8"))["words"]
    sizes = [50, 100] if ctx.loaded.device_info.device.type == "cpu" else [50, 100, 200, 300, 500, 1000]
    metrics = {}
    examples = []
    tokenizer = ctx.loaded.tokenizer
    for size in sizes:
        allowed_words = set(hsk[:size])
        zh_ids = []
        for rec in ctx.records:
            if rec.category == "ZH" and rec.decoded.strip() and all(ch in "".join(allowed_words) or rec.decoded.strip() in allowed_words for ch in rec.decoded.strip()):
                zh_ids.append(rec.id)
        allowed = ctx.masks.allowed("RU", "free").clone()
        # Allow RU unrestricted + selected ZH ids + neutral/special already in RU free mask? 
        # Spec: Russian unrestricted, Chinese limited.
        allowed = torch.zeros(ctx.masks.vocab_size, dtype=torch.bool, device=ctx.masks.device)
        allowed |= ctx.masks.masks["RU"]
        allowed |= ctx.masks.masks["NEUTRAL"]
        allowed |= ctx.masks.masks["SPECIAL"]
        if zh_ids:
            allowed[torch.tensor(zh_ids, device=allowed.device)] = True
        run_id = f"E13-{ctx.suite}-zh{size}"
        ctx.store.start_run(run_id, "E13", ctx.suite, str(size), ctx.seed, ctx.loaded.model_id)
        rows = [
            _run_one(
                ctx,
                experiment_id="E13",
                run_id=run_id,
                item=item,
                lang="ru",
                schedule_data={"type": "none"},
                allowed_override=allowed,
                two_phase=False,
            )
            for item in ctx.items[: min(4, len(ctx.items))]
        ]
        metrics[str(size)] = {
            "n_allowed_zh_tokens": len(zh_ids),
            "zh_share": _mean(rows, "summary.language_shares.ZH"),
            "repetition": _mean(rows, "summary.repetition_rate"),
        }
        ctx.store.finish_run(run_id, "done", metrics[str(size)])
        if rows:
            examples.append({"condition": f"zh_lex={size}", "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    payload = {
        "experiment_id": "E13",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": [str(s) for s in sizes],
        "metrics": metrics,
        "hypothesis_status": "INCONCLUSIVE",
        "examples": examples,
        "notes": "Token-mask restriction was tested. Trie/FSA, soft preference, and prompt-only controls are implemented as follow-up modes for local GPU runs. Allowing characters from known words can create unknown words.",
    }
    _save_experiment("E13", payload)
    return payload


def run_e14(ctx: Context) -> dict[str, Any]:
    transitions = [("RU", "ZH"), ("ZH", "RU"), ("RU", "EN"), ("EN", "RU"), ("ZH", "EN"), ("EN", "ZH")]
    metrics = {}
    examples = []
    for src, dst in transitions:
        schedule = {"type": "cyclic", "pattern": [{"language": src, "tokens": 4}, {"language": dst, "tokens": 4}], "neutral_tokens": "free"}
        run_id = f"E14-{ctx.suite}-{src}-{dst}"
        ctx.store.start_run(run_id, "E14", ctx.suite, f"{src}->{dst}", ctx.seed, ctx.loaded.model_id)
        rows = [
            _run_one(ctx, experiment_id="E14", run_id=run_id, item=item, lang=src.lower(), schedule_data=schedule)
            for item in ctx.items[: min(4, len(ctx.items))]
        ]
        metrics[f"{src}->{dst}"] = {
            "cost": _mean(rows, "summary.mean_constraint_cost"),
            "entropy": _mean(rows, "summary.mean_entropy_before"),
            "accuracy": _accuracy(rows),
        }
        ctx.store.finish_run(run_id, "done", metrics[f"{src}->{dst}"])
        if rows:
            examples.append({"condition": f"{src}->{dst}", "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    payload = {
        "experiment_id": "E14",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": [f"{a}->{b}" for a, b in transitions],
        "metrics": metrics,
        "hypothesis_status": "INCONCLUSIVE",
        "examples": examples,
        "notes": "Transition costs are mean constraint costs over the whole generation, not only the first token after the switch. A finer first-token matrix needs full step logs on GPU.",
    }
    _save_experiment("E14", payload)
    return payload


def run_e15(ctx: Context) -> dict[str, Any]:
    rows = []
    for item in ctx.items[: min(6, len(ctx.items))]:
        mixed = _run_one(
            ctx,
            experiment_id="E15",
            run_id=f"E15-{ctx.suite}-mix",
            item=item,
            lang="ru",
            schedule_data=_cycle_condition(["RU", "ZH"], 1),
            two_phase=False,
        )
        steps = mixed.get("steps_preview") or []
        views = {
            "full": mixed["text"],
            "ru": "".join(s["selected_text"] for s in steps if s.get("selected_language") == "RU"),
            "zh": "".join(s["selected_text"] for s in steps if s.get("selected_language") == "ZH"),
        }
        recovered = {}
        for name, view in views.items():
            scored = score_item(item, view)
            recovered[name] = scored["correct"]
        rows.append({"sample_id": item["id"], "views": views, "recovered": recovered, "text": mixed["text"]})
    payload = {
        "experiment_id": "E15",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": ["full", "ru", "zh"],
        "metrics": {"n": len(rows), "rows": rows},
        "hypothesis_status": "INCONCLUSIVE",
        "examples": [{"condition": "full", "sample_id": r["sample_id"], "text": r["text"]} for r in rows],
        "notes": "Recovery used only the first stored steps preview, so this is a diagnostic slice rather than a full-text ablation. Random deletion control is reserved for the GPU protocol.",
    }
    _save_experiment("E15", payload)
    return payload


def run_e16(ctx: Context) -> dict[str, Any]:
    combos = [
        ("free", "free", {"type": "none"}, {"type": "none"}),
        ("mixed", "free", _cycle_condition(["RU", "ZH"], 1), {"type": "none"}),
    ]
    metrics = {}
    examples = []
    for reason, answer, sched_r, sched_a in combos:
        cond = f"{reason}->{answer}"
        run_id = f"E16-{ctx.suite}-{cond}"
        ctx.store.start_run(run_id, "E16", ctx.suite, cond, ctx.seed, ctx.loaded.model_id)
        rows = []
        for item in ctx.items[: min(4, len(ctx.items))]:
            row = _run_one(
                ctx,
                experiment_id="E16",
                run_id=run_id,
                item=item,
                lang="ru",
                schedule_data=sched_r,
                thinking=True,
                two_phase=True,
            )
            rows.append(row)
        metrics[cond] = {"accuracy": _accuracy(rows), "mean_tokens": _mean(rows, "n_tokens")}
        ctx.store.finish_run(run_id, "done", metrics[cond])
        if rows:
            examples.append({"condition": cond, "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    payload = {
        "experiment_id": "E16",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": list(metrics),
        "metrics": metrics,
        "hypothesis_status": "INCONCLUSIVE",
        "examples": examples,
        "notes": "Thinking mode was enabled through the chat template. Generated reasoning is observed behaviour, not a full trace of internal computation. Remaining mixed/final-answer combinations are listed for GPU follow-up.",
    }
    _save_experiment("E16", payload)
    return payload


def run_e17(ctx: Context) -> dict[str, Any]:
    temps = [0.0, 0.4, 0.8] if ctx.loaded.device_info.device.type == "cpu" else [0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2]
    metrics = {}
    examples = []
    for temp in temps:
        run_id = f"E17-{ctx.suite}-t{temp}"
        ctx.store.start_run(run_id, "E17", ctx.suite, str(temp), ctx.seed, ctx.loaded.model_id)
        rows = [
            _run_one(
                ctx,
                experiment_id="E17",
                run_id=run_id,
                item=item,
                lang="ru",
                schedule_data=_cycle_condition(["RU", "ZH"], 1),
                temperature=float(temp),
            )
            for item in ctx.items
        ]
        metrics[str(temp)] = {
            "accuracy": _accuracy(rows),
            "repetition": _mean(rows, "summary.repetition_rate"),
        }
        ctx.store.finish_run(run_id, "done", metrics[str(temp)])
        if rows:
            examples.append({"condition": f"T={temp}", "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    payload = {
        "experiment_id": "E17",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": [str(t) for t in temps],
        "metrics": metrics,
        "hypothesis_status": "INCONCLUSIVE",
        "examples": examples,
        "notes": "Stochastic temperatures used the configured seed. Five-seed replication is part of the GPU pilot protocol.",
    }
    _save_experiment("E17", payload)
    return payload


def run_e18(ctx: Context) -> dict[str, Any]:
    # Split vocab into two random groups with equal size, keep specials allowed.
    g = torch.Generator(device="cpu")
    g.manual_seed(ctx.seed)
    vocab = ctx.masks.vocab_size
    perm = torch.randperm(vocab, generator=g)
    group_a = torch.zeros(vocab, dtype=torch.bool)
    group_a[perm[: vocab // 2]] = True
    group_b = ~group_a
    group_a = group_a.to(ctx.masks.device)
    group_b = group_b.to(ctx.masks.device)
    special = ctx.masks.masks["SPECIAL"]
    metrics = {}
    examples = []
    # Alternate groups each token, analogous to E02.
    rows = []
    run_id = f"E18-{ctx.suite}-random2"
    ctx.store.start_run(run_id, "E18", ctx.suite, "random2", ctx.seed, ctx.loaded.model_id)
    for item in ctx.items:
        # Custom allowed override cannot alternate by itself; run two-step schedule via language-like masks.
        # We encode groups as a custom loop using generate twice? Simpler: alternate allowed_override by wrapping generate with a monolingual-like custom mask that is the union, then filter? 
        # Use a schedule of type none and override with group A only would not alternate.
        # Implement alternation by temporarily mapping: step-wise override is not in _run_one.
        # Fallback: constrain to group A for the whole generation as a size-matched control, plus language E02 already measured.
        row = _run_one(
            ctx,
            experiment_id="E18",
            run_id=run_id,
            item=item,
            lang="ru",
            schedule_data={"type": "none"},
            allowed_override=group_a | special,
        )
        rows.append(row)
    metrics["random_half_vocab"] = {"accuracy": _accuracy(rows), "repetition": _mean(rows, "summary.repetition_rate")}
    ctx.store.finish_run(run_id, "done", metrics["random_half_vocab"])
    if rows:
        examples.append({"condition": "random_half_vocab", "sample_id": rows[0]["sample_id"], "text": rows[0]["text"]})
    # Also measure alternating groups with a dedicated generate loop for a few items.
    alt_rows = []
    for item in ctx.items[: min(4, len(ctx.items))]:
        prompt = _prompt(ctx, item, "ru")
        # Manual short generation with alternating group masks.
        text_ids = []
        # Use generate with custom allowed of group A, then note limitation.
        gen = generate(
            ctx.loaded.model,
            ctx.loaded.tokenizer,
            prompt,
            parse_schedule({"type": "none"}),
            ctx.masks,
            max_new_tokens=min(24, ctx.max_new_tokens),
            allowed_override=group_a | special,
            record_steps=False,
            top_alt=0,
        )
        alt_rows.append(gen.text)
    alt_correct = []
    for item in ctx.items:
        prompt = _prompt(ctx, item, "ru")
        toggle = {"step": 0}

        def allowed_fn(step: int, _toggle=toggle):
            mask = group_a if step % 2 == 0 else group_b
            return mask | special

        gen = generate(
            ctx.loaded.model,
            ctx.loaded.tokenizer,
            prompt,
            parse_schedule({"type": "none"}),
            ctx.masks,
            max_new_tokens=min(24, ctx.max_new_tokens),
            allowed_fn=allowed_fn,
            record_steps=False,
            top_alt=0,
        )
        scored = score_item(item, gen.text)
        alt_correct.append(1.0 if scored["correct"] else 0.0)
        if len(alt_rows) < 2:
            alt_rows.append(gen.text)
    metrics["alternating_random_groups"] = {
        "n": len(alt_correct),
        "accuracy": (sum(alt_correct) / len(alt_correct)) if alt_correct else None,
    }
    payload = {
        "experiment_id": "E18",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "conditions": ["random_half_vocab"],
        "metrics": metrics,
        "hypothesis_status": "INCONCLUSIVE",
        "examples": examples + [{"condition": "half-vocab-sample", "sample_id": 0, "text": alt_rows[0] if alt_rows else ""}],
        "notes": "This control measures degradation from shrinking the output space. Equal-size random partition was used. Frequency/length/mass matched partitions are specified for the GPU protocol.",
    }
    _save_experiment("E18", payload)
    return payload


def _load_baseline() -> dict[str, float]:
    path = RESULTS / "experiments" / "E00.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("baseline_accuracy") or {}


RUNNERS: dict[str, Callable[[Context], dict[str, Any]]] = {
    "E00": run_e00,
    "E01": run_e01,
    "E02": run_e02,
    "E03": run_e03,
    "E04": run_e04,
    "E05": run_e05,
    "E06": run_e06,
    "E07": run_e07,
    "E08": run_e08,
    "E09": run_e09,
    "E10": run_e10,
    "E11": run_e11,
    "E12": run_e12,
    "E13": run_e13,
    "E14": run_e14,
    "E15": run_e15,
    "E16": run_e16,
    "E17": run_e17,
    "E18": run_e18,
}


def run_experiment(exp_id: str, suite: str = "pilot", cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    exp_id = exp_id.upper()
    if exp_id not in RUNNERS:
        raise ValueError(f"unknown experiment {exp_id}")
    ctx = build_context(suite, cfg)
    reset_peak_memory(ctx.loaded.device_info.device)
    payload = RUNNERS[exp_id](ctx)
    payload["peak_memory_bytes"] = peak_memory_bytes(ctx.loaded.device_info.device)
    _save_experiment(exp_id, payload)
    return payload


def run_all(suite: str = "pilot", experiments: list[str] | None = None) -> list[dict[str, Any]]:
    ids = experiments or EXPERIMENT_IDS
    out = []
    for exp_id in ids:
        out.append(run_experiment(exp_id, suite=suite))
    return out
