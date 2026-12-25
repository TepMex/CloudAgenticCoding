from __future__ import annotations

from typing import Any

_EMBEDDER = None
_EMBED_NAME = None


def load_embedder(model_id: str):
    global _EMBEDDER, _EMBED_NAME
    if _EMBEDDER is not None and _EMBED_NAME == model_id:
        return _EMBEDDER
    try:
        from transformers import AutoModel, AutoTokenizer
        import torch

        tok = AutoTokenizer.from_pretrained(model_id)
        model = AutoModel.from_pretrained(model_id)
        model.eval()
        _EMBEDDER = (tok, model, torch)
        _EMBED_NAME = model_id
        return _EMBEDDER
    except Exception:
        _EMBEDDER = None
        return None


def cosine_similarity(a: str, b: str, model_id: str) -> float | None:
    packed = load_embedder(model_id)
    if packed is None:
        return None
    tok, model, torch = packed
    def embed(text: str):
        batch = tok(text, return_tensors="pt", truncation=True, max_length=256)
        with torch.no_grad():
            out = model(**batch)
            vec = out.last_hidden_state.mean(dim=1)[0]
            vec = vec / vec.norm().clamp_min(1e-12)
        return vec
    if not a.strip() or not b.strip():
        return 0.0
    va, vb = embed(a), embed(b)
    return float(torch.dot(va, vb).item())


def unload_embedder() -> None:
    global _EMBEDDER, _EMBED_NAME
    _EMBEDDER = None
    _EMBED_NAME = None
