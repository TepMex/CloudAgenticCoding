from __future__ import annotations

from typing import Any, Iterable

import torch
import torch.nn.functional as F


def auto_batch_size(device: torch.device, requested: int | None = None) -> int:
    if requested:
        return max(1, requested)
    if device.type == "cuda":
        return 8
    return 4


@torch.inference_mode()
def encode_batch(tokenizer, texts: list[str], device: torch.device) -> dict[str, torch.Tensor]:
    encoded = tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=256)
    return {key: value.to(device) for key, value in encoded.items()}


@torch.inference_mode()
def last_logits(model, tokenizer, texts: list[str], device: torch.device) -> torch.Tensor:
    batch = encode_batch(tokenizer, texts, device)
    out = model(input_ids=batch["input_ids"], attention_mask=batch.get("attention_mask"), use_cache=False)
    logits = out.logits
    # Last non-pad position per row.
    mask = batch.get("attention_mask")
    if mask is None:
        return logits[:, -1, :].float()
    lengths = mask.sum(dim=1) - 1
    rows = torch.arange(logits.size(0), device=logits.device)
    return logits[rows, lengths, :].float()


@torch.inference_mode()
def hidden_pooled(
    model,
    tokenizer,
    texts: list[str],
    device: torch.device,
    *,
    pooling: str = "mean",
    special_ids: set[int] | None = None,
) -> torch.Tensor:
    """Return [batch, layers, dim] pooled hidden states. Layer count is inferred."""
    batch = encode_batch(tokenizer, texts, device)
    out = model(
        input_ids=batch["input_ids"],
        attention_mask=batch.get("attention_mask"),
        output_hidden_states=True,
        use_cache=False,
    )
    hidden = torch.stack(out.hidden_states, dim=1)  # [B, L, T, D]
    mask = batch.get("attention_mask")
    ids = batch["input_ids"]
    pooled = []
    for b in range(hidden.size(0)):
        length = int(mask[b].sum().item()) if mask is not None else hidden.size(2)
        states = hidden[b, :, :length, :]
        token_ids = ids[b, :length]
        if pooling == "last":
            vec = states[:, -1, :]
        elif pooling == "last_lexical":
            idx = length - 1
            if special_ids:
                for j in range(length - 1, -1, -1):
                    if int(token_ids[j].item()) not in special_ids:
                        idx = j
                        break
            vec = states[:, idx, :]
        elif pooling == "mean_no_special":
            keep = torch.ones(length, dtype=torch.bool, device=states.device)
            if special_ids:
                for j in range(length):
                    if int(token_ids[j].item()) in special_ids:
                        keep[j] = False
            if not bool(keep.any()):
                keep[:] = True
            vec = states[:, keep, :].mean(dim=1)
        else:
            vec = states.mean(dim=1)
        pooled.append(vec.float())
    return torch.stack(pooled, dim=0)


def batched(items: list[Any], size: int) -> Iterable[list[Any]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def cosine_matrix(a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
    return F.normalize(a, dim=-1) @ F.normalize(b, dim=-1).T


def retrieval_metrics(query: torch.Tensor, keys: torch.Tensor, ks: tuple[int, ...] = (1, 5, 10)) -> dict[str, float]:
    sim = cosine_matrix(query, keys)
    ranks = []
    hits = {k: 0 for k in ks}
    n = query.size(0)
    for i in range(n):
        order = torch.argsort(sim[i], descending=True)
        rank = int((order == i).nonzero(as_tuple=False)[0].item()) + 1
        ranks.append(rank)
        for k in ks:
            if rank <= k:
                hits[k] += 1
    mrr = sum(1.0 / r for r in ranks) / max(n, 1)
    return {
        **{f"recall@{k}": hits[k] / max(n, 1) for k in ks},
        "mrr": mrr,
        "mean_rank": sum(ranks) / max(n, 1),
        "median_rank": float(sorted(ranks)[n // 2]) if ranks else float("nan"),
    }


def linear_cka(x: torch.Tensor, y: torch.Tensor) -> float:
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


@torch.inference_mode()
def teacher_force_logprob(model, tokenizer, prompt: str, continuation: str, device: torch.device) -> dict[str, Any]:
    prompt_ids = tokenizer(prompt, return_tensors="pt", add_special_tokens=False)["input_ids"][0]
    cont_ids = tokenizer(continuation, return_tensors="pt", add_special_tokens=False)["input_ids"][0]
    if cont_ids.numel() == 0:
        return {"logprob": float("-inf"), "n_tokens": 0, "mean_logprob": float("-inf"), "first_rank": None}
    ids = torch.cat([prompt_ids, cont_ids], dim=0).unsqueeze(0).to(device)
    out = model(input_ids=ids, use_cache=False)
    logits = out.logits[0].float()
    logprobs = []
    first_rank = None
    start = prompt_ids.numel()
    for j, tok in enumerate(cont_ids.tolist()):
        pos = start + j - 1
        dist = logits[pos]
        lp = F.log_softmax(dist, dim=-1)[tok]
        logprobs.append(float(lp.item()))
        if j == 0:
            first_rank = int((dist > dist[tok]).sum().item()) + 1
    total = sum(logprobs)
    n_chars = max(len(continuation), 1)
    return {
        "logprob": total,
        "n_tokens": len(logprobs),
        "mean_logprob": total / len(logprobs),
        "mean_logprob_per_char": total / n_chars,
        "first_rank": first_rank,
        "token_ids": cont_ids.tolist(),
    }
