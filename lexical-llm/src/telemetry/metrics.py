from __future__ import annotations

import math

import torch
import torch.nn.functional as F


def entropy_from_logits(logits: torch.Tensor) -> float:
    finite = torch.isfinite(logits)
    if not bool(finite.any()):
        return 0.0
    work = logits.clone()
    work = work.masked_fill(~finite, float("-inf"))
    log_probs = F.log_softmax(work, dim=-1)
    probs = log_probs.exp()
    ent = -(probs * torch.nan_to_num(log_probs, neginf=0.0)).sum()
    return float(ent.item())


def allowed_probability_mass(probs: torch.Tensor, allowed: torch.Tensor) -> float:
    if allowed is None:
        return 1.0
    if allowed.dtype != torch.bool:
        allowed = allowed.bool()
    if allowed.numel() != probs.numel():
        n = min(allowed.numel(), probs.numel())
        return float(probs[:n][allowed[:n]].sum().item())
    return float(probs[allowed].sum().item())


def constraint_pressure(p_allowed: float) -> float:
    p = min(max(p_allowed, 1e-12), 1.0)
    return float(-math.log(p))


def kl_modified_original(modified_logits: torch.Tensor, original_logits: torch.Tensor) -> float:
    p = F.softmax(modified_logits, dim=-1)
    log_p = F.log_softmax(modified_logits, dim=-1)
    log_q = F.log_softmax(original_logits, dim=-1)
    # KL(P_modified || P_original)
    kl = torch.sum(p * (log_p - log_q))
    value = float(kl.item())
    if math.isnan(value) or math.isinf(value):
        return 0.0
    return value


def topk_candidates(probs: torch.Tensor, tokenizer, k: int = 10, mask: torch.Tensor | None = None) -> list[dict]:
    work = probs.clone()
    if mask is not None:
        work = work.masked_fill(~mask, 0.0)
    k = min(k, work.numel())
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
