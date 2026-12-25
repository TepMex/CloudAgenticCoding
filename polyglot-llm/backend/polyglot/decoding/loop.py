from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

import torch
import torch.nn.functional as F

from polyglot.decoding.metrics_step import constraint_cost, entropy_from_logits, language_mass, logsumexp_mask
from polyglot.decoding.sampling import sample_token
from polyglot.masks.language import LanguageMasks, allowed_count, apply_hard_mask, apply_soft_mask
from polyglot.schedules.engine import LanguageSchedule
from polyglot.tokenizer.classify import language_of_category


@dataclass
class GenerationResult:
    text: str
    token_ids: list[int]
    steps: list[dict[str, Any]]
    stopped_reason: str
    tokens_per_second: float
    prompt_len: int
    extras: dict[str, Any] = field(default_factory=dict)


def _topk_for_mask(probs: torch.Tensor, mask: torch.Tensor, k: int, tokenizer) -> list[dict[str, Any]]:
    if k <= 0 or not bool(mask.any()):
        return []
    work = probs.clone()
    work = work.masked_fill(~mask, 0.0)
    k = min(k, int(mask.sum().item()), work.numel())
    if k <= 0:
        return []
    values, indices = torch.topk(work, k)
    rows = []
    for prob, idx in zip(values.tolist(), indices.tolist()):
        if prob <= 0:
            continue
        rows.append(
            {
                "id": int(idx),
                "text": tokenizer.decode([int(idx)], skip_special_tokens=False, clean_up_tokenization_spaces=False),
                "p": float(prob),
            }
        )
    return rows


@torch.inference_mode()
def generate(
    model,
    tokenizer,
    prompt: str,
    schedule: LanguageSchedule,
    masks: LanguageMasks,
    *,
    max_new_tokens: int = 64,
    temperature: float = 0.0,
    top_k: int = 0,
    top_p: float = 1.0,
    mask_mode: str = "hard",
    soft_lambda: float = 0.0,
    seed: int = 42,
    record_steps: bool = True,
    top_alt: int = 10,
    output_hidden_states: bool = False,
    experiment_id: str = "",
    run_id: str = "",
    sample_id: int | str = 0,
    eos_ids: set[int] | None = None,
    allowed_override: torch.Tensor | None = None,
    allowed_fn: Callable[[int], torch.Tensor] | None = None,
    on_step: Callable[[dict[str, Any]], None] | None = None,
) -> GenerationResult:
    device = masks.device
    encoded = tokenizer(prompt, return_tensors="pt")
    input_ids = encoded["input_ids"].to(device)
    attention_mask = encoded.get("attention_mask")
    if attention_mask is not None:
        attention_mask = attention_mask.to(device)
    prompt_len = int(input_ids.size(1))
    eos_ids = eos_ids or {i for i in [tokenizer.eos_token_id] if i is not None}
    if getattr(tokenizer, "pad_token_id", None) is not None:
        pass
    # Qwen chat end token.
    extra_eos = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if isinstance(extra_eos, int) and extra_eos >= 0:
        eos_ids.add(extra_eos)

    state = schedule.initial_state()
    past = None
    generated: list[int] = []
    steps: list[dict[str, Any]] = []
    hidden_last = []
    t0 = time.perf_counter()
    stopped = "max_new_tokens"
    generator = torch.Generator(device=device)
    generator.manual_seed(int(seed))

    next_ids = input_ids
    for step in range(max_new_tokens):
        kwargs: dict[str, Any] = {
            "input_ids": next_ids,
            "use_cache": True,
            "output_hidden_states": output_hidden_states,
        }
        if past is not None:
            kwargs["cache"] = past
        if attention_mask is not None and past is None:
            kwargs["attention_mask"] = attention_mask
        try:
            outputs = model(**kwargs)
        except TypeError:
            if past is not None:
                kwargs.pop("cache", None)
                kwargs["past_key_values"] = past
            outputs = model(**kwargs)
        past = getattr(outputs, "cache", None) or getattr(outputs, "past_key_values", None)
        logits = outputs.logits[0, -1, :].float()
        if logits.numel() > masks.vocab_size:
            logits = logits[: masks.vocab_size]
        raw_logits = logits
        raw_probs = F.softmax(raw_logits, dim=-1)
        entropy_before = entropy_from_logits(raw_logits)
        mass = language_mass(raw_probs, masks.language_mass_masks())

        required = schedule.required_language(state)
        strength = schedule.strength_at(state.step, default=soft_lambda)
        extra_ids = list(eos_ids)
        if schedule.custom_allowed:
            extra_ids.extend(schedule.custom_allowed)

        if allowed_fn is not None:
            allowed = allowed_fn(step).to(device=device)
        elif allowed_override is not None:
            allowed = allowed_override.to(device=device)
        elif required is None:
            allowed = torch.ones(masks.vocab_size, dtype=torch.bool, device=device)
        else:
            allowed = masks.allowed(required, schedule.neutral_tokens, extra_ids=extra_ids)

        if allowed_count(allowed) == 0:
            stopped = "empty_allowed_set"
            break

        custom_mask = allowed_fn is not None or allowed_override is not None
        if mask_mode == "soft" and (required is not None or custom_mask):
            bonus = allowed.to(dtype=raw_logits.dtype)
            constrained = apply_soft_mask(raw_logits, bonus, strength)
        elif required is None and not custom_mask:
            constrained = raw_logits
        else:
            constrained = apply_hard_mask(raw_logits, allowed)

        # Language constraints are applied before top-k / top-p.
        try:
            token_id = sample_token(
                constrained,
                temperature=temperature,
                top_k=top_k,
                top_p=top_p,
                generator=generator if temperature and temperature > 0 else None,
            )
        except RuntimeError:
            stopped = "empty_allowed_set"
            break

        masked_probs = F.softmax(constrained, dim=-1)
        raw_rank = int((raw_logits > raw_logits[token_id]).sum().item()) + 1
        selected_text = tokenizer.decode([token_id], skip_special_tokens=False, clean_up_tokenization_spaces=False)
        category = masks.categories[token_id] if token_id < len(masks.categories) else "OTHER"
        selected_lang = language_of_category(category)
        lang_prob = 0.0
        if required in {"RU", "ZH", "EN"}:
            # Numerically stable P(L) = exp(logsumexp(logits_L) - logsumexp(logits_all)).
            log_z = torch.logsumexp(raw_logits, dim=-1)
            log_l = logsumexp_mask(raw_logits, masks.masks[required])
            lang_prob = float(torch.exp(torch.tensor(log_l) - log_z).item()) if log_l != float("-inf") else 0.0
        cost = constraint_cost(lang_prob) if required in {"RU", "ZH", "EN"} else 0.0

        record = {
            "experiment_id": experiment_id,
            "run_id": run_id,
            "sample_id": sample_id,
            "step": step,
            "required_language": required,
            "selected_token_id": token_id,
            "selected_text": selected_text,
            "selected_language": selected_lang,
            "raw_probability": float(raw_probs[token_id].item()),
            "masked_probability": float(masked_probs[token_id].item()) if torch.isfinite(constrained[token_id]) else 0.0,
            "raw_rank": raw_rank,
            "entropy_before": entropy_before,
            "entropy_after": entropy_from_logits(constrained),
            "constraint_cost": cost,
            "language_mass": mass,
            "category": category,
        }
        if record_steps and top_alt:
            record["top_ru"] = _topk_for_mask(raw_probs, masks.masks["RU"], top_alt, tokenizer)
            record["top_zh"] = _topk_for_mask(raw_probs, masks.masks["ZH"], top_alt, tokenizer)
            record["top_en"] = _topk_for_mask(raw_probs, masks.masks["EN"], top_alt, tokenizer)
        if output_hidden_states and outputs.hidden_states is not None:
            hidden_last.append([h[0, -1, :].detach().float().cpu() for h in outputs.hidden_states])
        if record_steps:
            steps.append(record)
        if on_step:
            on_step(record)

        generated.append(token_id)
        schedule.observe(state, category, selected_text, is_special=category == "SPECIAL")
        if token_id in eos_ids:
            stopped = "eos"
            break
        next_ids = torch.tensor([[token_id]], device=device, dtype=input_ids.dtype)
        if attention_mask is not None:
            attention_mask = torch.cat(
                [attention_mask, torch.ones((1, 1), device=device, dtype=attention_mask.dtype)], dim=1
            )

    elapsed = max(time.perf_counter() - t0, 1e-9)
    text = tokenizer.decode(generated, skip_special_tokens=True, clean_up_tokenization_spaces=False)
    tps = len(generated) / elapsed
    extras = {"schedule_state": {"switches": state.switches, "steps": state.step}}
    if hidden_last:
        extras["n_hidden_steps"] = len(hidden_last)
    return GenerationResult(
        text=text,
        token_ids=generated,
        steps=steps,
        stopped_reason=stopped,
        tokens_per_second=tps,
        prompt_len=prompt_len,
        extras=extras,
    )
