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


def language_mass(probs: torch.Tensor, masks: dict[str, torch.Tensor]) -> dict[str, float]:
    out = {}
    for name, mask in masks.items():
        out[name] = float(probs[mask].sum().item()) if mask.any() else 0.0
    return out


def constraint_cost(language_probability: float) -> float:
    p = min(max(language_probability, 1e-12), 1.0)
    return float(-math.log(p))


def logsumexp_mask(logits: torch.Tensor, mask: torch.Tensor) -> float:
    if not bool(mask.any()):
        return float("-inf")
    selected = logits[mask]
    return float(torch.logsumexp(selected, dim=-1).item())
