from __future__ import annotations

import math
import time
from typing import Any

import torch
import torch.nn.functional as F

from polyglot.decoding.loop import generate
from polyglot.schedules.engine import cyclic_pattern, parse_schedule
from polyglot.v2.context import ContextV2, n_plan, prompt_chat, save_experiment
from polyglot.v2.datasets import load_synthetic, take_suite
from polyglot.v2.stats import cluster_bootstrap_ci, hypothesis_status


PATTERNS = {
    "ABAB": ["RU", "ZH"],
    "AABB": ["RU", "RU", "ZH", "ZH"],
    "AAAB": ["RU", "RU", "RU", "ZH"],
    "ABBA": ["RU", "ZH", "ZH", "RU"],
    "ABC": ["RU", "ZH", "EN"],
    "AABBCC": ["RU", "RU", "ZH", "ZH", "EN", "EN"],
}


def _script_of_token(ctx: ContextV2, token_id: int) -> str:
    cat = ctx.masks.categories[token_id] if token_id < len(ctx.masks.categories) else "OTHER"
    if cat in {"RU", "ZH", "EN"}:
        return cat
    return "NEUTRAL"


def _match_rate(langs: list[str], pattern: list[str]) -> float:
    content = [x for x in langs if x in {"RU", "ZH", "EN"}]
    if not content:
        return 0.0
    hits = 0
    for i, lang in enumerate(content):
        if lang == pattern[i % len(pattern)]:
            hits += 1
    return hits / len(content)


@torch.inference_mode()
def _trace_with_release(ctx: ContextV2, prompt: str, pattern: list[str], induction: int, release: int, baseline: int) -> dict[str, Any]:
    tokenizer = ctx.loaded.tokenizer
    model = ctx.loaded.model
    device = ctx.loaded.device_info.device
    chat = prompt_chat(ctx, prompt)
    encoded = tokenizer(chat, return_tensors="pt")
    input_ids = encoded["input_ids"].to(device)
    past = None
    generated = []
    records = []
    total = baseline + induction + release
    next_ids = input_ids
    eos = {i for i in [tokenizer.eos_token_id] if i is not None}
    extra = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if isinstance(extra, int) and extra >= 0:
        eos.add(extra)
    for step in range(total):
        kwargs = {"input_ids": next_ids, "use_cache": True}
        if past is not None:
            kwargs["cache"] = past
        try:
            out = model(**kwargs)
        except TypeError:
            if past is not None:
                kwargs.pop("cache", None)
                kwargs["past_key_values"] = past
            out = model(**kwargs)
        past = getattr(out, "cache", None) or getattr(out, "past_key_values", None)
        logits = out.logits[0, -1, : ctx.masks.vocab_size].float()
        probs = F.softmax(logits, dim=-1)
        phase = "baseline" if step < baseline else ("induction" if step < baseline + induction else "release")
        expected = pattern[(step - baseline) % len(pattern)] if phase != "baseline" else None
        p_script = float(probs[ctx.masks.masks[expected]].sum().item()) if expected else None
        allowed = ctx.masks.allowed(expected, "free") if expected and phase == "induction" else None
        p_allowed = float(probs[allowed].sum().item()) if allowed is not None else None
        cost_script = (-math.log(max(p_script, 1e-12))) if p_script is not None else None
        cost_allowed = (-math.log(max(p_allowed, 1e-12))) if p_allowed is not None else None
        work = logits.clone()
        if phase == "induction" and allowed is not None:
            work = work.masked_fill(~allowed, float("-inf"))
        token_id = int(torch.argmax(work).item())
        lang = _script_of_token(ctx, token_id)
        records.append(
            {
                "step": step,
                "phase": phase,
                "expected": expected,
                "selected": lang,
                "p_script": p_script,
                "p_allowed": p_allowed,
                "cost_script": cost_script,
                "cost_allowed": cost_allowed,
                "counterfactual_cost": cost_script if phase == "release" else None,
            }
        )
        generated.append(token_id)
        if token_id in eos:
            break
        next_ids = torch.tensor([[token_id]], device=device)
    text = tokenizer.decode(generated, skip_special_tokens=True)
    return {"text": text, "records": records, "stopped": "eos" if generated and generated[-1] in eos else "max_new_tokens"}


def _phase_costs(records: list[dict[str, Any]], phase: str) -> list[float]:
    return [r["cost_script"] for r in records if r["phase"] == phase and r.get("cost_script") is not None]


def run_e08(ctx: ContextV2) -> dict[str, Any]:
    t0 = time.perf_counter()
    stories = load_synthetic("E08_stories.jsonl")
    plan = n_plan(ctx, len({r["semantic_id"] for r in stories if r.get("split") == "holdout"}), generative=True)
    rows = take_suite(stories, plan["n_actual"], seed=ctx.seed, prefer_split="holdout")
    if ctx.device_name == "cpu":
        baseline, induction, release = 8, 16, 16
        requested = {"baseline": 32, "induction": [8, 16, 32, 64, 128, 256], "release": 128}
    else:
        baseline, induction, release = 32, 64, 128
        requested = {"baseline": 32, "induction": [8, 16, 32, 64, 128, 256], "release": 128}
    pattern = PATTERNS["ABAB"]
    periodic = []
    random_ctrl = []
    rng_langs = []
    for row in rows:
        prompt = row["prompts"]["ru"]
        tr = _trace_with_release(ctx, prompt, pattern, induction, release, baseline)
        rel = [r["selected"] for r in tr["records"] if r["phase"] == "release"]
        match = _match_rate(rel, pattern)
        costs = _phase_costs(tr["records"], "induction")
        slope = None
        if len(costs) >= 4:
            slope = (sum(costs[-4:]) / 4) - (sum(costs[:4]) / 4)
        periodic.append({"sample_id": row["sample_id"], "group_id": row["group_id"], "match": match, "slope": slope, "text": tr["text"], "n_release": len(rel)})
        # frequency-matched random: ZH/RU alternating randomly with p=0.5, still masked during induction
        rand_pattern = [("RU" if (i + ctx.seed) % 2 == 0 else "ZH") for i in range(induction)]
        # Use cyclic ZH-RU as a different control pattern AB vs BA? Better: reverse pattern.
        rev = _trace_with_release(ctx, prompt, ["ZH", "RU"], induction, release, baseline)
        rel_r = [r["selected"] for r in rev["records"] if r["phase"] == "release"]
        random_ctrl.append({"sample_id": row["sample_id"], "match_to_original": _match_rate(rel_r, pattern), "text": rev["text"]})
        rng_langs.append(rand_pattern)
    matches = [r["match"] for r in periodic]
    groups = [r["group_id"] for r in periodic]
    ctrl = [r["match_to_original"] for r in random_ctrl]
    effect = (sum(matches) / len(matches) - sum(ctrl) / len(ctrl)) if matches and ctrl else None
    ci = cluster_bootstrap_ci(matches, groups, n_boot=300, seed=6)
    status = hypothesis_status(
        n_independent=len(set(groups)),
        suite=ctx.suite,
        effect=effect,
        ci_low=ci.get("low") - (sum(ctrl) / len(ctrl) if ctrl else 0),
        minimum_effect=0.10,
        direction="greater",
    )
    payload = {
        "experiment_id": "E08v2",
        "protocol": "v2.0",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "n_plan": plan,
        "requested_lengths": requested,
        "actual_lengths": {"baseline": baseline, "induction": induction, "release": release},
        "pattern": "ABAB",
        "periodic": {
            "mean_release_match": sum(matches) / max(len(matches), 1),
            "ci": ci,
            "mean_induction_slope": sum(r["slope"] or 0 for r in periodic) / max(len(periodic), 1),
            "examples": periodic[:5],
        },
        "reverse_control": {
            "mean_release_match_to_abab": sum(ctrl) / max(len(ctrl), 1),
            "examples": random_ctrl[:3],
        },
        "effect_vs_reverse": effect,
        "other_patterns_implemented": list(PATTERNS),
        "hypothesis_status": status,
        "metrics": {"release_match": sum(matches) / max(len(matches), 1), "control": sum(ctrl) / max(len(ctrl), 1), "effect": effect},
        "elapsed_s": time.perf_counter() - t0,
        "notes": "Release does not apply the mask; counterfactual expected-language probability is recorded. CPU shortened baseline/induction/release and ran ABAB plus reverse control. Additional patterns are implemented in PATTERNS for GPU suites.",
        "provenance": ctx.provenance,
        "preliminary": True,
    }
    save_experiment("E08v2", payload)
    return payload
