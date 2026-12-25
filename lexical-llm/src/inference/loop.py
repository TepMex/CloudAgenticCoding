from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import torch
import torch.nn.functional as F

from src.inference.sampling import sample_token
from src.strategies.base import DecodeState, DecodeStrategy
from src.telemetry.metrics import (
    allowed_probability_mass,
    constraint_pressure,
    entropy_from_logits,
    kl_modified_original,
    topk_candidates,
)


@dataclass
class GenerationResult:
    text: str
    token_ids: list[int]
    steps: list[dict[str, Any]]
    stopped_reason: str
    tokens_per_second: float
    time_to_first_token: float
    elapsed: float
    extras: dict[str, Any] = field(default_factory=dict)


def _next_logits_transformers(model, input_ids, attention_mask, past):
    kwargs: dict[str, Any] = {"input_ids": input_ids, "use_cache": True}
    if past is not None:
        kwargs["past_key_values"] = past
        try:
            outputs = model(**kwargs)
        except TypeError:
            kwargs.pop("past_key_values")
            kwargs["cache"] = past
            outputs = model(**kwargs)
    else:
        if attention_mask is not None:
            kwargs["attention_mask"] = attention_mask
        outputs = model(**kwargs)
    past = getattr(outputs, "past_key_values", None) or getattr(outputs, "cache", None)
    logits = outputs.logits[0, -1, :].float()
    return logits, past


def _next_logits_llama(model, token_ids: list[int], evaluated: int):
    if evaluated <= 0 or evaluated > len(token_ids):
        model.reset()
        model.eval(token_ids)
        evaluated = len(token_ids)
    elif evaluated < len(token_ids):
        model.eval(token_ids[evaluated:])
        evaluated = len(token_ids)
    n = int(getattr(model, "n_tokens", evaluated))
    logits = torch.tensor(model.scores[n - 1], dtype=torch.float32)
    return logits, evaluated


@torch.inference_mode()
def generate(
    runtime,
    prompt: str,
    strategy: DecodeStrategy,
    *,
    max_new_tokens: int = 128,
    temperature: float = 0.0,
    top_k: int = 0,
    top_p: float = 1.0,
    seed: int = 42,
    record_steps: bool = True,
    rollback: dict[str, Any] | None = None,
) -> GenerationResult:
    tokenizer = runtime.tokenizer
    encoded = tokenizer(prompt, return_tensors="pt")
    prompt_ids = encoded["input_ids"][0].tolist()
    device = runtime.device_info.device if runtime.backend == "transformers" else torch.device("cpu")
    input_ids = encoded["input_ids"].to(device) if runtime.backend == "transformers" else None
    attention_mask = encoded.get("attention_mask")
    if attention_mask is not None and runtime.backend == "transformers":
        attention_mask = attention_mask.to(device)

    eos_ids = strategy.catalog.eos
    state = DecodeState()
    generated: list[int] = []
    steps: list[dict[str, Any]] = []
    past = None
    stopped = "max_new_tokens"
    generator = torch.Generator(device=device)
    try:
        generator.manual_seed(int(seed))
    except Exception:
        generator = None
    t0 = time.perf_counter()
    ttft = 0.0
    next_ids = input_ids
    banned_continuations: dict[tuple[int, ...], set[int]] = {}
    rollbacks = 0
    fallback_soft = False
    retries_left = int((rollback or {}).get("max_retries", 0))
    rollback_depth = int((rollback or {}).get("rollback_depth", 5))
    dead_end_p = float((rollback or {}).get("dead_end_probability", 0.05))

    llama_ids = list(prompt_ids)
    llama_evaluated = 0

    for step in range(max_new_tokens):
        if runtime.backend == "llama.cpp":
            logits, llama_evaluated = _next_logits_llama(runtime.model, llama_ids, llama_evaluated)
        else:
            logits, past = _next_logits_transformers(runtime.model, next_ids, attention_mask, past)
        raw_logits = logits.float().cpu() if logits.device.type != "cpu" else logits.float()
        raw_probs = F.softmax(raw_logits, dim=-1)
        entropy_before = entropy_from_logits(raw_logits)
        constrained, info = strategy.apply(raw_logits, state, raw_probs)
        allowed = info.get("allowed_mask")
        if allowed is None:
            allowed = torch.isfinite(constrained)
        p_allowed = allowed_probability_mass(raw_probs, allowed[: raw_probs.numel()] if allowed.numel() != raw_probs.numel() else allowed)
        prefix_key = tuple(generated)
        if prefix_key in banned_continuations:
            for bad in banned_continuations[prefix_key]:
                if 0 <= bad < constrained.numel():
                    constrained[bad] = float("-inf")

        # Dead-end / rollback
        orig_top = int(torch.argmax(raw_logits).item())
        if rollback and retries_left > 0 and step > 0:
            modified_probs = F.softmax(constrained, dim=-1)
            top_p_allowed = float(modified_probs.max().item()) if torch.isfinite(constrained).any() else 0.0
            punctuation_loop = len(generated) >= 6 and all(
                tokenizer.decode([tid], skip_special_tokens=True).strip() in {"", "。", "，", "、", ".", ","}
                for tid in generated[-6:]
            )
            premature_eos = False
            dead = p_allowed < dead_end_p or top_p_allowed < dead_end_p or punctuation_loop or premature_eos
            if dead and len(generated) >= 1:
                depth = min(rollback_depth, len(generated))
                rejected = generated[-1]
                generated = generated[:-depth]
                llama_ids = prompt_ids + generated
                llama_evaluated = 0
                # rebuild state
                state = DecodeState()
                for tid in generated:
                    state = strategy.observe(state, tid)
                banned_continuations.setdefault(tuple(generated), set()).add(rejected)
                past = None
                next_ids = torch.tensor([prompt_ids + generated], device=device) if runtime.backend == "transformers" else None
                retries_left -= 1
                rollbacks += 1
                continue

        try:
            token_id = sample_token(
                constrained.to(device) if runtime.backend == "transformers" else constrained,
                temperature=temperature,
                top_k=top_k,
                top_p=top_p,
                generator=generator if temperature and temperature > 0 else None,
            )
        except RuntimeError:
            if rollback and strategy.cfg.allow_fallback_soft and not fallback_soft:
                fallback_soft = True
                strategy.cfg.mode = "soft"
                strategy.cfg.penalty = 5.0
                continue
            stopped = "empty_allowed_set"
            break

        if step == 0:
            ttft = time.perf_counter() - t0
        modified_probs = F.softmax(constrained, dim=-1)
        raw_rank = int((raw_logits > raw_logits[token_id]).sum().item()) + 1
        mod_rank = int((constrained > constrained[token_id]).sum().item()) + 1
        selected_text = tokenizer.decode([token_id], skip_special_tokens=False, clean_up_tokenization_spaces=False)
        forced = orig_top != token_id
        record = {
            "step": step,
            "selected_token": selected_text,
            "selected_token_id": token_id,
            "original_probability": float(raw_probs[token_id].item()) if token_id < raw_probs.numel() else 0.0,
            "modified_probability": float(modified_probs[token_id].item()) if token_id < modified_probs.numel() and torch.isfinite(constrained[token_id]) else 0.0,
            "original_rank": raw_rank,
            "modified_rank": mod_rank,
            "allowed_probability_mass": p_allowed,
            "constraint_pressure": constraint_pressure(p_allowed),
            "entropy_before": entropy_before,
            "entropy_after": entropy_from_logits(constrained),
            "entropy_reduction": entropy_before - entropy_from_logits(constrained),
            "applied_penalty": info.get("applied_penalty", 0.0),
            "forced_choice": forced,
            "original_surprisal": float(-torch.log(raw_probs[token_id].clamp_min(1e-12)).item()) if token_id < raw_probs.numel() else 0.0,
            "kl_modified_original": kl_modified_original(constrained, raw_logits[: constrained.numel()]),
            "rollback": False,
            "top_candidates_before": topk_candidates(raw_probs, tokenizer, 10) if record_steps else [],
            "top_candidates_after": topk_candidates(modified_probs, tokenizer, 10) if record_steps else [],
        }
        if record_steps:
            steps.append(record)
        generated.append(token_id)
        llama_ids.append(token_id)
        state = strategy.observe(state, token_id)
        if token_id in eos_ids:
            stopped = "eos"
            break
        if runtime.backend == "transformers":
            next_ids = torch.tensor([[token_id]], device=device, dtype=torch.long)
            if attention_mask is not None:
                attention_mask = torch.cat(
                    [attention_mask, torch.ones((1, 1), device=device, dtype=attention_mask.dtype)], dim=1
                )

    elapsed = max(time.perf_counter() - t0, 1e-9)
    text = tokenizer.decode(generated, skip_special_tokens=True, clean_up_tokenization_spaces=False).strip()
    extras = {
        "rollbacks": rollbacks,
        "fallback_soft": fallback_soft,
        "pending_utf8": state.pending.hex(),
        "history": state.history,
    }
    return GenerationResult(
        text=text,
        token_ids=generated,
        steps=steps,
        stopped_reason=stopped,
        tokens_per_second=len(generated) / elapsed,
        time_to_first_token=ttft,
        elapsed=elapsed,
        extras=extras,
    )
