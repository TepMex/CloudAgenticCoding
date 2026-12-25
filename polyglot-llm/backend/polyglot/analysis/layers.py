from __future__ import annotations

from typing import Any

import torch
import torch.nn.functional as F


@torch.inference_mode()
def hidden_stack(model, tokenizer, text: str, device: torch.device) -> torch.Tensor:
    encoded = tokenizer(text, return_tensors="pt")
    input_ids = encoded["input_ids"].to(device)
    out = model(input_ids=input_ids, output_hidden_states=True, use_cache=False)
    # [layers+1, seq, dim]
    states = torch.stack([h[0].float() for h in out.hidden_states], dim=0)
    return states


def cosine(a: torch.Tensor, b: torch.Tensor) -> float:
    return float(F.cosine_similarity(a.flatten(), b.flatten(), dim=0).item())


def mean_pool(states: torch.Tensor) -> torch.Tensor:
    return states.mean(dim=1)


def last_token(states: torch.Tensor) -> torch.Tensor:
    return states[:, -1, :]


def linear_cka(x: torch.Tensor, y: torch.Tensor) -> float:
    """Linear CKA for matrices [n, d]."""
    if x.ndim != 2 or y.ndim != 2 or x.size(0) != y.size(0) or x.size(0) < 2:
        return float("nan")
    x = x - x.mean(0, keepdim=True)
    y = y - y.mean(0, keepdim=True)
    hsic = torch.norm(x.T @ y, p="fro") ** 2
    nx = torch.norm(x.T @ x, p="fro")
    ny = torch.norm(y.T @ y, p="fro")
    denom = nx * ny
    if float(denom) == 0:
        return float("nan")
    return float((hsic / denom).item())


def retrieval_accuracy(query: torch.Tensor, keys: torch.Tensor) -> float:
    """query/keys: [n, d]; correct match is the same index."""
    q = F.normalize(query, dim=-1)
    k = F.normalize(keys, dim=-1)
    sim = q @ k.T
    pred = sim.argmax(dim=-1)
    gold = torch.arange(query.size(0), device=query.device)
    return float((pred == gold).float().mean().item())


def logit_lens(model, tokenizer, hidden: torch.Tensor, masks, top_k: int = 5) -> dict[str, list[dict[str, Any]]]:
    # Apply final norm if present, then lm head.
    h = hidden
    norm = getattr(getattr(model, "model", None), "norm", None)
    if norm is not None:
        h = norm(h.to(next(model.parameters()).dtype))
    lm_head = model.get_output_embeddings()
    logits = lm_head(h).float()
    probs = torch.softmax(logits, dim=-1)
    out = {}
    for lang in ("RU", "ZH", "EN"):
        mask = masks.masks[lang]
        work = probs.clone()
        work = work.masked_fill(~mask, 0)
        k = min(top_k, int(mask.sum().item()))
        vals, ids = torch.topk(work, k)
        rows = []
        for p, idx in zip(vals.tolist(), ids.tolist()):
            rows.append({"id": int(idx), "text": tokenizer.decode([int(idx)]), "p": float(p)})
        out[lang] = rows
    return out
