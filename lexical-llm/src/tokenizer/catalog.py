from __future__ import annotations

from dataclasses import dataclass

import torch

from src.tokenizer.bytes import eos_ids, special_ids, token_raw_to_bytes
from src.tokenizer.utf8_guard import Utf8Error, Utf8Guard, split_complete_utf8
from src.vocabulary.han import is_han
from src.vocabulary.profile import Profile


@dataclass
class TokenCatalog:
    vocab_size: int
    token_bytes: list[bytes]
    complete_text: list[str | None]
    unknown_counts: list[int]
    han_counts: list[int]
    incomplete: list[bool]
    eos: set[int]
    banned: set[int]
    special: set[int]

    def empty_hard_mask(self, guard: Utf8Guard, profile: Profile) -> torch.Tensor:
        allowed = torch.zeros(self.vocab_size, dtype=torch.bool)
        if profile.unrestricted:
            allowed[:] = True
            for idx in self.banned:
                if idx not in self.eos:
                    allowed[idx] = False
            return allowed
        for i in range(self.vocab_size):
            if i in self.eos:
                allowed[i] = True
                continue
            if i in self.banned:
                continue
            decision = guard.simulate(b"", i, "")
            allowed[i] = bool(decision.ok)
        return allowed


def build_catalog(tokenizer, profile: Profile) -> tuple[TokenCatalog, Utf8Guard]:
    special = special_ids(tokenizer)
    eos = eos_ids(tokenizer)
    vocab_size = max(len(tokenizer), int(getattr(tokenizer, "vocab_size", 0) or 0))
    # Include added special ids.
    vocab_size = max(vocab_size, max(special) + 1 if special else vocab_size)
    token_bytes: list[bytes] = []
    complete_text: list[str | None] = []
    unknown_counts: list[int] = []
    han_counts: list[int] = []
    incomplete: list[bool] = []
    guard = Utf8Guard(
        token_bytes=[],  # filled after list is built; replaced below
        known_characters=set(profile.known_characters),
        protected_terms=set(profile.protected_terms),
        unrestricted=profile.unrestricted,
    )
    for token_id in range(vocab_size):
        raw = tokenizer.convert_ids_to_tokens(token_id)
        if raw is None:
            raw = ""
        if not isinstance(raw, str):
            raw = str(raw)
        b = token_raw_to_bytes(raw)
        token_bytes.append(b)
        if token_id in special:
            complete_text.append("")
            unknown_counts.append(0)
            han_counts.append(0)
            incomplete.append(False)
            continue
        try:
            text, pending = split_complete_utf8(b)
        except Utf8Error:
            complete_text.append(None)
            unknown_counts.append(0)
            han_counts.append(0)
            incomplete.append(True)
            continue
        if pending:
            complete_text.append(None)
            unknown_counts.append(0)
            han_counts.append(0)
            incomplete.append(True)
        else:
            complete_text.append(text)
            han = [ch for ch in text if is_han(ch)]
            unknown = guard.unknown_after_protected(text)
            unknown_counts.append(len(unknown))
            han_counts.append(len(han))
            incomplete.append(False)
    guard.token_bytes = token_bytes
    banned = set(special) - eos
    catalog = TokenCatalog(
        vocab_size=vocab_size,
        token_bytes=token_bytes,
        complete_text=complete_text,
        unknown_counts=unknown_counts,
        han_counts=han_counts,
        incomplete=incomplete,
        eos=eos,
        banned=banned,
        special=special,
    )
    return catalog, guard
