from __future__ import annotations

import torch
import torch.nn.functional as F


def apply_top_k_top_p(logits: torch.Tensor, top_k: int = 0, top_p: float = 1.0) -> torch.Tensor:
    filtered = logits.clone()
    vocab = filtered.size(-1)
    if top_k and 0 < top_k < vocab:
        kth = torch.topk(filtered, top_k).values[..., -1, None]
        filtered = filtered.masked_fill(filtered < kth, float("-inf"))
    if top_p < 1.0:
        sorted_logits, sorted_idx = torch.sort(filtered, descending=True)
        probs = F.softmax(sorted_logits, dim=-1)
        cumsum = torch.cumsum(probs, dim=-1)
        mask = cumsum > top_p
        mask[..., 0] = False
        sorted_logits = sorted_logits.masked_fill(mask, float("-inf"))
        filtered = torch.full_like(filtered, float("-inf")).scatter(-1, sorted_idx, sorted_logits)
    return filtered


def sample_token(
    logits: torch.Tensor,
    temperature: float,
    top_k: int = 0,
    top_p: float = 1.0,
    generator: torch.Generator | None = None,
) -> int:
    """Sample from already-constrained logits. Constraints must be applied first."""
    work = apply_top_k_top_p(logits, top_k=top_k, top_p=top_p)
    if not torch.isfinite(work).any():
        raise RuntimeError("empty_allowed_set")
    if temperature is None or temperature <= 0:
        return int(torch.argmax(work).item())
    probs = F.softmax(work / max(temperature, 1e-6), dim=-1)
    if generator is None:
        idx = torch.multinomial(probs, 1)
    else:
        # multinomial generator must match tensor device; fall back if needed.
        try:
            idx = torch.multinomial(probs, 1, generator=generator)
        except RuntimeError:
            idx = torch.multinomial(probs, 1)
    return int(idx.item())
