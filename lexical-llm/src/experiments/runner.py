from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, float):
        if math.isinf(obj):
            return "inf" if obj > 0 else "-inf"
        if math.isnan(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    return obj

from src.config import load_config
from src.data import load_split, verify_dataset
from src.device import peak_memory_bytes, reset_peak_memory
from src.inference.loader import load_runtime
from src.inference.loop import generate
from src.inference.prompts import chat_prompt, render_prompt
from src.paths import CACHE, RAW, ensure_dirs
from src.strategies.base import DecodeStrategy
from src.strategies.registry import EXPERIMENT_IDS, config_for
from src.tokenizer.catalog import build_catalog
from src.vocabulary.coverage import character_coverage, unique_character_coverage, word_coverage
from src.vocabulary.profile import load_profile

_CATALOG_CACHE: dict[tuple, tuple] = {}


def _catalog_for(tokenizer, profile):
    key = (id(tokenizer), profile.profile_id, tuple(sorted(profile.protected_terms)), profile.unrestricted)
    if key not in _CATALOG_CACHE:
        _CATALOG_CACHE[key] = build_catalog(tokenizer, profile)
    return _CATALOG_CACHE[key]


def _hash_payload(payload: dict[str, Any]) -> str:
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def sample_metrics(source: str, output: str, profile, extra_protected: list[str], gen_meta: dict[str, Any]) -> dict[str, Any]:
    cc = character_coverage(output, profile, extra_protected)
    wc = word_coverage(output, profile, extra_protected, method="jieba")
    wc_alt = word_coverage(output, profile, extra_protected, method="fmm")
    return {
        **cc,
        **{f"jieba_{k}": v for k, v in wc.items() if k != "word_counts"},
        "alt_word_coverage": wc_alt["word_coverage"],
        "unique_character_coverage": unique_character_coverage(output, profile, extra_protected),
        "unknown_words": wc["unknown_words"],
        **gen_meta,
    }


def _prompt_for(experiment_id: str, item: dict[str, Any], profile, draft: str | None = None, unknown: list[str] | None = None) -> tuple[str, str]:
    source = item["source"]
    if experiment_id == "E15" and draft is not None:
        return render_prompt(source, "iterative", draft=draft, unknown_words="、".join(unknown or [])), "iterative"
    if experiment_id == "E20":
        return render_prompt(source, "explain"), "explain"
    if experiment_id == "E21":
        chars = "".join(sorted(profile.known_characters)[:400])
        words = "、".join(sorted(profile.known_words)[:200])
        block = f"汉字：{chars}\n词语：{words}"
        return render_prompt(source, "vocab", vocab_block=block), "vocab"
    return render_prompt(source, "baseline"), "baseline"


def run_one(
    runtime,
    experiment_id: str,
    item: dict[str, Any],
    profile_id: str,
    *,
    seed: int,
    max_new_tokens: int,
    temperature: float,
    overrides: dict[str, Any] | None = None,
    record_steps: bool = True,
) -> dict[str, Any]:
    profile = load_profile(profile_id, extra_protected=item.get("protected_terms") or [])
    source = item["source"]
    t0 = time.perf_counter()
    if experiment_id == "E00":
        output = source
        result = {
            "id": item["id"],
            "category": item.get("category"),
            "kind": item.get("kind"),
            "experiment_id": experiment_id,
            "profile_id": profile_id,
            "seed": seed,
            "source": source,
            "output": output,
            "stopped_reason": "copy",
            "steps": [],
            "elapsed": 0.0,
            "tokens_per_second": None,
            "time_to_first_token": None,
            "rollbacks": 0,
            "fallback_soft": False,
        }
        result["metrics"] = sample_metrics(source, output, profile, item.get("protected_terms") or [], {"elapsed": 0.0})
        return result

    catalog, guard = _catalog_for(runtime.tokenizer, profile)
    cfg = config_for(experiment_id, overrides)
    strategy = DecodeStrategy(cfg, profile, guard, catalog)
    enable_thinking = experiment_id == "E19"
    prompt_text, prompt_kind = _prompt_for(experiment_id, item, profile)
    prompt = chat_prompt(runtime.tokenizer, prompt_text, enable_thinking=enable_thinking)
    rollback = None
    if experiment_id == "E13":
        rollback = {"rollback_depth": 5, "max_retries": 3, "dead_end_probability": 0.05}

    def _generate(prompt_s: str, seed_s: int, strat: DecodeStrategy):
        return generate(
            runtime,
            prompt_s,
            strat,
            max_new_tokens=max_new_tokens,
            temperature=temperature if experiment_id != "E14" else max(temperature, 0.7),
            seed=seed_s,
            record_steps=record_steps,
            rollback=rollback,
        )

    candidates = []
    n_cand = 1
    if experiment_id == "E14":
        n_cand = int((overrides or {}).get("candidates", 2))
    gens = []
    for i in range(n_cand):
        gen = _generate(prompt, seed + i * 17, strategy)
        gens.append(gen)
        candidates.append(gen.text)

    chosen = gens[0]
    if experiment_id == "E14" and len(gens) > 1:
        # Select without gold keys: coverage + length sanity + low repetition.
        from src.evaluation.quality import ngram_repetition

        def score(g):
            cc = character_coverage(g.text, profile, item.get("protected_terms") or [])["character_coverage"]
            wc = word_coverage(g.text, profile, item.get("protected_terms") or [])["word_coverage"]
            rep = ngram_repetition(g.text)
            length_pen = abs((len(g.text) / max(len(source), 1)) - 1.0)
            return 0.45 * cc + 0.35 * wc - 0.15 * rep - 0.05 * length_pen

        chosen = max(gens, key=score)

    output = chosen.text
    iterations = []
    if experiment_id == "E15":
        extra = int((overrides or {}).get("iterations", 1))
        draft = output
        iterations.append(draft)
        for it in range(extra):
            wc = word_coverage(draft, profile, item.get("protected_terms") or [])
            unknown = wc["unknown_words"][:12]
            if not unknown:
                break
            ptxt, _ = _prompt_for("E15", item, profile, draft=draft, unknown=unknown)
            prompt_i = chat_prompt(runtime.tokenizer, ptxt, enable_thinking=False)
            gen_i = _generate(prompt_i, seed + 101 + it, strategy)
            draft = gen_i.text
            iterations.append(draft)
            chosen = gen_i
        output = draft

    elapsed = time.perf_counter() - t0
    step_summary = {}
    if chosen.steps:
        pressures = [s["constraint_pressure"] for s in chosen.steps]
        forced = [1.0 if s.get("forced_choice") else 0.0 for s in chosen.steps]
        step_summary = {
            "mean_constraint_pressure": sum(pressures) / len(pressures),
            "forced_choice_rate": sum(forced) / len(forced),
            "mean_entropy_before": sum(s["entropy_before"] for s in chosen.steps) / len(chosen.steps),
            "mean_kl": sum(s["kl_modified_original"] for s in chosen.steps) / len(chosen.steps),
            "mean_allowed_mass": sum(s["allowed_probability_mass"] for s in chosen.steps) / len(chosen.steps),
        }
    payload = {
        "id": item["id"],
        "category": item.get("category"),
        "kind": item.get("kind"),
        "experiment_id": experiment_id,
        "profile_id": profile_id,
        "seed": seed,
        "source": source,
        "protected_terms": item.get("protected_terms") or [],
        "output": output,
        "candidates": candidates if experiment_id == "E14" else None,
        "iterations": iterations or None,
        "prompt_kind": prompt_kind,
        "enable_thinking": enable_thinking,
        "stopped_reason": chosen.stopped_reason,
        "steps": chosen.steps if record_steps else [],
        "elapsed": elapsed,
        "tokens_per_second": chosen.tokens_per_second,
        "time_to_first_token": chosen.time_to_first_token,
        "rollbacks": chosen.extras.get("rollbacks", 0),
        "fallback_soft": chosen.extras.get("fallback_soft", False),
        "n_tokens": len(chosen.token_ids),
        "model_id": runtime.model_id,
        "backend": runtime.backend,
        "quantized": runtime.quantized,
        "dtype": runtime.dtype,
        "target_protocol": runtime.target_protocol,
    }
    payload["metrics"] = sample_metrics(
        source,
        output,
        profile,
        item.get("protected_terms") or [],
        {
            "elapsed": elapsed,
            "tokens_per_second": chosen.tokens_per_second,
            **step_summary,
        },
    )
    return payload


def phase_items(phase: str) -> list[dict[str, Any]]:
    if phase == "smoke":
        return load_split("smoke", with_keys=False)
    if phase in {"development", "optimization"}:
        return load_split("dev", with_keys=False)
    if phase == "final":
        return load_split("test", with_keys=False)
    if phase == "literary":
        return load_split("paragraphs", with_keys=False)
    raise ValueError(phase)


def run_phase(
    phase: str,
    *,
    experiments: list[str] | None = None,
    profiles: list[str] | None = None,
    resume: bool = True,
    record_steps: bool = True,
    limit: int | None = None,
) -> dict[str, Any]:
    ensure_dirs()
    verify_dataset()
    cfg = load_config()
    phase_cfg = cfg.get("phases", {}).get(phase, {})
    items = phase_items(phase)
    if limit:
        items = items[:limit]
    exp_ids = experiments or phase_cfg.get("experiments") or EXPERIMENT_IDS
    if exp_ids == "all":
        exp_ids = EXPERIMENT_IDS
    profile_ids = profiles or phase_cfg.get("profiles") or ["V1000"]
    seeds = phase_cfg.get("seeds") or [cfg.get("sampling", {}).get("seed", 42)]
    if phase != "final":
        seeds = [seeds[0] if isinstance(seeds, list) else seeds]
    max_new = int(phase_cfg.get("max_new_tokens", cfg.get("sampling", {}).get("max_new_tokens", 128)))
    temperature = float(cfg.get("sampling", {}).get("temperature", 0.0))

    runtime = None
    need_model = any(e != "E00" for e in exp_ids)
    if need_model:
        runtime = load_runtime(cfg)
        reset_peak_memory(runtime.device_info.device)

    summary = {"phase": phase, "runs": [], "model": None if runtime is None else runtime.model_id}
    for profile_id in profile_ids:
        for experiment_id in exp_ids:
            for seed in seeds:
                run_key = {
                    "phase": phase,
                    "experiment_id": experiment_id,
                    "profile_id": profile_id,
                    "seed": seed,
                    "max_new_tokens": max_new,
                    "model": None if runtime is None else runtime.model_id,
                    "n_items": len(items),
                }
                digest = _hash_payload(run_key)
                out_path = RAW / phase / f"{experiment_id}_{profile_id}_seed{seed}_{digest}.json"
                out_path.parent.mkdir(parents=True, exist_ok=True)
                if resume and out_path.exists():
                    summary["runs"].append({"path": str(out_path), "skipped": True, **run_key})
                    continue
                rows = []
                for item in items:
                    rows.append(
                        run_one(
                            runtime,
                            experiment_id,
                            item,
                            profile_id,
                            seed=int(seed),
                            max_new_tokens=max_new,
                            temperature=temperature,
                            record_steps=record_steps and experiment_id in {"E01", "E02", "E05", "E11", "E12", "E13"},
                        )
                    )
                blob = {
                    "config": run_key,
                    "runtime_notes": None if runtime is None else runtime.notes,
                    "peak_memory_bytes": None if runtime is None else peak_memory_bytes(runtime.device_info.device),
                    "items": rows,
                }
                out_path.write_text(json.dumps(_json_safe(blob), ensure_ascii=False), encoding="utf-8")
                summary["runs"].append({"path": str(out_path), "skipped": False, "n": len(rows), **run_key})
    (CACHE / f"last_{phase}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
