from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import torch

from src.tokenizer.catalog import TokenCatalog
from src.tokenizer.utf8_guard import Utf8Error, Utf8Guard, split_complete_utf8
from src.vocabulary.han import is_han
from src.vocabulary.profile import Profile
from src.vocabulary.trie import CharTrie


@dataclass
class DecodeState:
    pending: bytes = b""
    history: str = ""
    generated_ids: list[int] = field(default_factory=list)
    step: int = 0
    unknown_budget_used: int = 0
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass
class StrategyConfig:
    experiment_id: str
    mode: str = "none"
    penalty: float = 0.0
    lambda_max: float = 8.0
    gamma: float = 1.0
    alpha: float = 1.0
    target_coverage: float = 1.0
    word_hard: bool = True
    dynamic_thresholds: list[tuple[float, float | None]] | None = None
    allow_fallback_soft: bool = False


class DecodeStrategy:
    def __init__(
        self,
        cfg: StrategyConfig,
        profile: Profile,
        guard: Utf8Guard,
        catalog: TokenCatalog,
    ) -> None:
        self.cfg = cfg
        self.profile = profile
        self.guard = guard
        self.catalog = catalog
        self.word_trie = CharTrie(set(profile.known_words) | set(profile.known_characters) | set(profile.protected_terms))
        self._empty_hard: torch.Tensor | None = None
        self._empty_utf8: torch.Tensor | None = None
        self._fam: torch.Tensor | None = None
        self.unknown_counts = torch.tensor(catalog.unknown_counts, dtype=torch.float32)
        self.han_counts = torch.tensor(catalog.han_counts, dtype=torch.float32)

    def _hard_allowed_empty(self) -> torch.Tensor:
        if self._empty_hard is None:
            self._empty_hard = self.catalog.empty_hard_mask(self.guard, self.profile)
        return self._empty_hard

    def _hard_mask_for_state(self, state: DecodeState, device: torch.device) -> torch.Tensor:
        old = self.cfg.mode
        self.cfg.mode = "hard"
        try:
            return self.allowed_mask(state, device)
        finally:
            self.cfg.mode = old

    def _utf8_mask_for_state(self, state: DecodeState, device: torch.device) -> torch.Tensor:
        old = self.cfg.mode
        self.cfg.mode = "soft"
        try:
            return self.allowed_mask(state, device)
        finally:
            self.cfg.mode = old

    def _utf8_allowed_empty(self) -> torch.Tensor:
        if self._empty_utf8 is None:
            vocab = self.catalog.vocab_size
            allowed = torch.zeros(vocab, dtype=torch.bool)
            for i in range(vocab):
                if i in self.catalog.banned:
                    continue
                if i in self.catalog.eos:
                    allowed[i] = True
                    continue
                raw = self.catalog.token_bytes[i]
                try:
                    _, pending = split_complete_utf8(raw)
                    allowed[i] = pending == b"" or self.guard.viable_pending(pending)
                except Utf8Error:
                    allowed[i] = False
            self._empty_utf8 = allowed
        return self._empty_utf8

    def allowed_mask(self, state: DecodeState, device: torch.device) -> torch.Tensor:
        vocab = min(self.catalog.vocab_size, self.unknown_counts.numel())
        hard = self.cfg.mode in {"hard"} or (self.cfg.mode == "word" and self.cfg.word_hard) or (
            self.cfg.mode == "budget" and self.cfg.target_coverage >= 0.999
        )
        if self.profile.unrestricted or self.cfg.mode in {"none", "copy"}:
            allowed = torch.ones(vocab, dtype=torch.bool)
        elif state.pending == b"" and hard and self.guard.history_is_closed(state.history):
            allowed = self._hard_allowed_empty().clone()
            if self.cfg.mode == "word" and self.cfg.word_hard:
                allowed_idx = torch.nonzero(allowed, as_tuple=False).flatten().tolist()
                for i in allowed_idx:
                    if i in self.catalog.eos:
                        continue
                    text = self.catalog.complete_text[i]
                    if text is None:
                        continue
                    if not self._word_ok(state.history, text, b""):
                        allowed[i] = False
        elif state.pending == b"" and not hard:
            allowed = self._utf8_allowed_empty().clone()
        else:
            allowed = torch.zeros(vocab, dtype=torch.bool)
            for token_id in range(vocab):
                if token_id in self.catalog.banned:
                    continue
                if token_id in self.catalog.eos:
                    allowed[token_id] = state.pending == b""
                    continue
                if hard:
                    decision = self.guard.simulate(state.pending, token_id, state.history)
                    if decision.ok and (self.cfg.mode != "word" or self._word_ok(state.history, decision.text, decision.pending)):
                        allowed[token_id] = True
                else:
                    try:
                        _, pending = split_complete_utf8(state.pending + self.catalog.token_bytes[token_id])
                        if pending == b"" or self.guard.viable_pending(pending):
                            allowed[token_id] = True
                    except Utf8Error:
                        allowed[token_id] = False
        for idx in self.catalog.banned:
            if 0 <= idx < allowed.numel():
                allowed[idx] = False
        if state.pending:
            for idx in self.catalog.eos:
                if 0 <= idx < allowed.numel():
                    allowed[idx] = False
        if not bool(allowed.any()) and state.pending == b"":
            for idx in self.catalog.eos:
                if 0 <= idx < allowed.numel():
                    allowed[idx] = True
        return allowed.to(device)

    def _word_ok(self, history: str, new_text: str, pending: bytes) -> bool:
        if pending:
            return True
        # Only the trailing Han run can change when a new token is appended.
        prefix = history
        for term in sorted(self.profile.protected_terms, key=len, reverse=True):
            prefix = prefix.replace(term, " ")
            new_text = new_text.replace(term, " ")
        trail = []
        for ch in reversed(prefix):
            if is_han(ch):
                trail.append(ch)
            else:
                break
        run = "".join(reversed(trail))
        for ch in new_text:
            if is_han(ch):
                run += ch
            else:
                if run and not self._segmentable(run):
                    return False
                run = ""
        if run and not (self._segmentable(run) or self.word_trie.can_extend(run)):
            return False
        return True

    def _segmentable(self, run: str) -> bool:
        n = len(run)
        ok = [False] * (n + 1)
        ok[0] = True
        for i in range(n):
            if not ok[i]:
                continue
            for length in range(1, min(8, n - i) + 1):
                piece = run[i : i + length]
                if self.word_trie.is_word(piece) or piece in self.profile.known_characters:
                    ok[i + length] = True
        return ok[n]

    def apply(self, logits: torch.Tensor, state: DecodeState, raw_probs: torch.Tensor) -> tuple[torch.Tensor, dict[str, Any]]:
        info: dict[str, Any] = {"applied_penalty": 0.0, "mode": self.cfg.mode}
        vocab = min(logits.numel(), self.catalog.vocab_size)
        work = logits[:vocab]
        allowed = self.allowed_mask(state, work.device)
        if allowed.numel() != work.numel():
            allowed = allowed[: work.numel()]
        # P_A is always the mass of the hard character-allowed set, even for soft/dynamic modes.
        hard_allowed = self._hard_mask_for_state(state, work.device)
        if hard_allowed.numel() != work.numel():
            hard_allowed = hard_allowed[: work.numel()]
        p_allowed = float(raw_probs[: hard_allowed.numel()][hard_allowed].sum().item()) if bool(hard_allowed.any()) else 0.0
        info["allowed_probability_mass_hardset"] = p_allowed
        constrained = work.clone()

        if self.profile.unrestricted or self.cfg.mode in {"none", "copy"}:
            for idx in self.catalog.banned:
                if 0 <= idx < constrained.numel():
                    constrained[idx] = float("-inf")
            info["allowed_mask"] = torch.isfinite(constrained)
            out = logits.clone()
            out[:vocab] = constrained
            return out, info

        mode = self.cfg.mode
        if mode == "hard" or (mode == "word" and self.cfg.word_hard) or (mode == "budget" and self.cfg.target_coverage >= 0.999):
            constrained = constrained.masked_fill(~allowed, float("-inf"))
            info["applied_penalty"] = float("inf")
        elif mode == "dynamic":
            penalty = self._dynamic_penalty(p_allowed)
            utf8_ok = self._utf8_mask_for_state(state, work.device)
            if penalty is None:
                constrained = constrained.masked_fill(~hard_allowed, float("-inf"))
                info["applied_penalty"] = float("inf")
            else:
                info["applied_penalty"] = float(penalty)
                constrained = self._soft_unknown(constrained, hard_allowed, float(penalty), state)
                constrained = constrained.masked_fill(~utf8_ok[: constrained.numel()], float("-inf"))
        elif mode == "continuous":
            lam = float(self.cfg.lambda_max) * (max(p_allowed, 0.0) ** float(self.cfg.gamma))
            info["applied_penalty"] = lam
            utf8_ok = self._utf8_mask_for_state(state, work.device)
            constrained = self._soft_unknown(constrained, hard_allowed, lam, state)
            constrained = constrained.masked_fill(~utf8_ok[: constrained.numel()], float("-inf"))
        elif mode == "budget":
            lam = self._budget_penalty(state)
            info["applied_penalty"] = lam
            utf8_ok = self._utf8_mask_for_state(state, work.device)
            constrained = self._soft_unknown(constrained, hard_allowed, lam, state)
            constrained = constrained.masked_fill(~utf8_ok[: constrained.numel()], float("-inf"))
        else:
            info["applied_penalty"] = float(self.cfg.penalty)
            constrained = self._soft_variable(constrained, state, float(self.cfg.penalty))
            # still forbid invalid utf-8 / banned
            utf8_ok = self.allowed_mask(state, constrained.device)
            # For soft modes allowed_mask currently uses hard=false path when mode not hard/word.
            constrained = constrained.masked_fill(~utf8_ok, float("-inf"))

        for idx in self.catalog.banned:
            if 0 <= idx < constrained.numel():
                constrained[idx] = float("-inf")
        if state.pending:
            for idx in self.catalog.eos:
                if 0 <= idx < constrained.numel():
                    constrained[idx] = float("-inf")
        info["allowed_mask"] = hard_allowed if not (self.profile.unrestricted or self.cfg.mode in {"none", "copy"}) else torch.isfinite(constrained)
        out = logits.clone()
        out[:vocab] = constrained
        if logits.numel() > vocab:
            out[vocab:] = float("-inf")
        return out, info

    def _soft_unknown(self, logits: torch.Tensor, allowed: torch.Tensor, penalty: float, state: DecodeState) -> torch.Tensor:
        if penalty <= 0:
            utf8_ok = self.allowed_mask(DecodeState(pending=state.pending, history=state.history), logits.device)
            # keep utf-8 validity even with zero penalty
            soft_cfg_mode = self.cfg.mode
            self.cfg.mode = "soft"
            utf8_ok = self.allowed_mask(state, logits.device)
            self.cfg.mode = soft_cfg_mode
            return logits.masked_fill(~utf8_ok, float("-inf"))
        logits = logits.clone()
        logits[~allowed] = logits[~allowed] - penalty
        return logits

    def _soft_variable(self, logits: torch.Tensor, state: DecodeState, penalty: float) -> torch.Tensor:
        logits = logits.clone()
        unk = self.unknown_counts[: logits.numel()].to(logits.device)
        han = self.han_counts[: logits.numel()].to(logits.device)
        mode = self.cfg.mode
        if state.pending:
            # Fall back to per-token simulate for the rare incomplete prefix.
            for token_id in range(logits.numel()):
                u, h = self.guard.token_unknown_count(token_id)
                # recompute unknown on completed text after pending
                decision = self.guard.simulate(state.pending, token_id, state.history)
                produced_unknown = len(self.guard.unknown_after_protected(state.history + decision.text)) - len(
                    self.guard.unknown_after_protected(state.history)
                )
                produced_unknown = max(produced_unknown, 0)
                produced_han = sum(1 for ch in decision.text if is_han(ch))
                logits[token_id] = logits[token_id] - self._penalty_value(mode, penalty, produced_unknown, produced_han, token_id, state, decision)
            return logits
        if mode == "soft":
            logits = logits - penalty * (unk > 0).to(logits.dtype)
        elif mode == "proportional":
            logits = logits - penalty * unk.to(logits.dtype)
        elif mode == "normalized":
            frac = torch.zeros_like(unk)
            nonzero = han > 0
            frac[nonzero] = unk[nonzero] / han[nonzero]
            logits = logits - penalty * frac.to(logits.dtype)
        elif mode == "familiarity":
            if not hasattr(self, "_fam") or self._fam is None:
                self._fam = torch.tensor([self._token_familiarity(i) for i in range(self.catalog.vocab_size)], dtype=torch.float32)
            fam = self._fam[: logits.numel()].to(device=logits.device, dtype=logits.dtype)
            logits = logits - penalty * torch.pow(1.0 - fam, self.cfg.alpha)
        elif mode == "word":
            for token_id in range(logits.numel()):
                text = self.catalog.complete_text[token_id] or ""
                if not self._word_ok(state.history, text, b"" if not self.catalog.incomplete[token_id] else b"\x00"):
                    logits[token_id] = logits[token_id] - penalty
        else:
            logits = logits - penalty * (unk > 0).to(logits.dtype)
        return logits

    def _penalty_value(self, mode, penalty, unk, han, token_id, state, decision) -> float:
        if mode == "proportional":
            return penalty * unk
        if mode == "normalized":
            return penalty * ((unk / han) if han else (penalty and unk > 0))
        if mode == "familiarity":
            fam = self._token_familiarity(token_id)
            return penalty * ((1.0 - fam) ** self.cfg.alpha)
        if mode == "word":
            return 0.0 if self._word_ok(state.history, decision.text, decision.pending) else penalty
        return penalty if unk > 0 else 0.0

    def _dynamic_penalty(self, p_allowed: float) -> float | None:
        thresholds = self.cfg.dynamic_thresholds or [
            (0.90, None),
            (0.70, 8.0),
            (0.50, 5.0),
            (0.25, 3.0),
            (0.10, 1.0),
            (0.00, 0.0),
        ]
        for cutoff, penalty in thresholds:
            if p_allowed >= cutoff:
                return penalty
        return 0.0

    def _budget_penalty(self, state: DecodeState) -> float:
        target = round(self.cfg.target_coverage, 2)
        base = {0.90: 1.0, 0.95: 2.0, 0.97: 3.0, 0.98: 5.0, 0.99: 8.0, 1.0: 12.0}.get(target, 5.0)
        return base + 0.5 * state.unknown_budget_used

    def _token_familiarity(self, token_id: int) -> float:
        text = self.catalog.complete_text[token_id]
        if not text:
            return 1.0
        chars = [ch for ch in text if is_han(ch)]
        if not chars:
            return 1.0
        if self.profile.word_familiarity:
            vals = []
            for ch in chars:
                if ch in self.profile.known_characters:
                    vals.append(float(self.profile.word_familiarity.get(ch, 0.85)))
                else:
                    vals.append(0.0)
            return sum(vals) / len(vals)
        known = sum(1 for ch in chars if ch in self.profile.known_characters)
        return known / len(chars)

    def observe(self, state: DecodeState, token_id: int) -> DecodeState:
        decision = self.guard.simulate(state.pending, token_id, state.history)
        history = state.history + (decision.text or "")
        unk = len(set(self.guard.unknown_after_protected(history)))
        return DecodeState(
            pending=decision.pending if decision.ok or decision.pending else b"",
            history=history,
            generated_ids=state.generated_ids + [token_id],
            step=state.step + 1,
            unknown_budget_used=unk,
            extras=state.extras,
        )
