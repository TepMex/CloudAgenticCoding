from __future__ import annotations

from dataclasses import dataclass

import torch

from polyglot.tokenizer.classify import LANGUAGE_CATEGORIES, NEUTRAL_CATEGORIES, TokenRecord


@dataclass
class LanguageMasks:
    vocab_size: int
    device: torch.device
    masks: dict[str, torch.Tensor]
    categories: list[str]

    def allowed(
        self,
        language: str | None,
        neutral_mode: str,
        extra_ids: list[int] | None = None,
        banned_ids: list[int] | None = None,
    ) -> torch.Tensor:
        allowed = torch.zeros(self.vocab_size, dtype=torch.bool, device=self.device)
        if language is None or language == "ANY":
            allowed[:] = True
        else:
            if language in self.masks:
                allowed |= self.masks[language]
            if neutral_mode in {"free", "counted"}:
                allowed |= self.masks["NEUTRAL"]
            # BYTE/MIXED/OTHER stay forbidden under language constraints unless ANY.
        if extra_ids:
            idx = torch.tensor(extra_ids, device=self.device, dtype=torch.long)
            idx = idx[(idx >= 0) & (idx < self.vocab_size)]
            allowed[idx] = True
        # EOS / special completion tokens are always allowed so generation can stop.
        allowed |= self.masks["SPECIAL"]
        if banned_ids:
            idx = torch.tensor(banned_ids, device=self.device, dtype=torch.long)
            idx = idx[(idx >= 0) & (idx < self.vocab_size)]
            allowed[idx] = False
        return allowed

    def language_mass_masks(self) -> dict[str, torch.Tensor]:
        return {
            "RU": self.masks["RU"],
            "ZH": self.masks["ZH"],
            "EN": self.masks["EN"],
            "OTHER": ~(self.masks["RU"] | self.masks["ZH"] | self.masks["EN"]),
        }


def build_language_masks(records: list[TokenRecord], vocab_size: int, device: torch.device) -> LanguageMasks:
    cats = ["OTHER"] * vocab_size
    tensors = {
        "RU": torch.zeros(vocab_size, dtype=torch.bool, device=device),
        "ZH": torch.zeros(vocab_size, dtype=torch.bool, device=device),
        "EN": torch.zeros(vocab_size, dtype=torch.bool, device=device),
        "NEUTRAL": torch.zeros(vocab_size, dtype=torch.bool, device=device),
        "SPECIAL": torch.zeros(vocab_size, dtype=torch.bool, device=device),
        "NUM": torch.zeros(vocab_size, dtype=torch.bool, device=device),
        "PUNCT": torch.zeros(vocab_size, dtype=torch.bool, device=device),
        "SPACE": torch.zeros(vocab_size, dtype=torch.bool, device=device),
    }
    for rec in records:
        if rec.id < 0 or rec.id >= vocab_size:
            continue
        cats[rec.id] = rec.category
        if rec.category in LANGUAGE_CATEGORIES:
            tensors[rec.category][rec.id] = True
        elif rec.category in NEUTRAL_CATEGORIES:
            tensors["NEUTRAL"][rec.id] = True
            if rec.category in tensors:
                tensors[rec.category][rec.id] = True
        if rec.category == "SPECIAL":
            tensors["SPECIAL"][rec.id] = True
            tensors["NEUTRAL"][rec.id] = True
    return LanguageMasks(vocab_size=vocab_size, device=device, masks=tensors, categories=cats)


def apply_hard_mask(logits: torch.Tensor, allowed: torch.Tensor) -> torch.Tensor:
    """Set forbidden logits to -inf. Operates on the logits device."""
    masked = logits.clone()
    fill = torch.finfo(masked.dtype).min
    # Use -inf when dtype supports it; finfo.min is a safe fallback for fp16.
    if masked.dtype in {torch.float32, torch.float64, torch.bfloat16}:
        fill_value = float("-inf")
    else:
        fill_value = fill
    masked = masked.masked_fill(~allowed, fill_value)
    return masked


def apply_soft_mask(logits: torch.Tensor, bonus_mask: torch.Tensor, strength: float) -> torch.Tensor:
    if strength == 0:
        return logits
    return logits + strength * bonus_mask.to(dtype=logits.dtype)


def allowed_count(allowed: torch.Tensor) -> int:
    return int(allowed.sum().item())
