from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any


NEUTRAL_MODES = {"strict", "free", "counted"}


@dataclass
class ScheduleState:
    step: int = 0
    lang_index: int = 0
    tokens_in_block: int = 0
    words_in_block: int = 0
    current_language: str | None = None
    switches: int = 0
    history: list[str | None] = field(default_factory=list)
    disabled: bool = False


@dataclass
class LanguageSchedule:
    type: str
    pattern: list[dict[str, Any]]
    neutral_tokens: str = "free"
    seed: int = 42
    switch_prob: float = 0.5
    languages: list[str] = field(default_factory=lambda: ["RU", "ZH", "EN"])
    disable_after: int | None = None
    lambda_start: float | None = None
    lambda_end: float | None = None
    unit: str = "token"  # token | word | sentence | comma | paragraph
    hidden_period: int | None = None
    custom_allowed: list[int] | None = None

    def __post_init__(self) -> None:
        if self.neutral_tokens not in NEUTRAL_MODES:
            raise ValueError(f"unknown neutral_tokens: {self.neutral_tokens}")
        if not self.pattern and self.type in {"cyclic", "hidden_periodic"}:
            raise ValueError("cyclic schedule requires a pattern")
        self._rng = random.Random(self.seed)

    def clone_fresh(self) -> "LanguageSchedule":
        return parse_schedule(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "pattern": self.pattern,
            "neutral_tokens": self.neutral_tokens,
            "seed": self.seed,
            "switch_prob": self.switch_prob,
            "languages": self.languages,
            "disable_after": self.disable_after,
            "lambda_start": self.lambda_start,
            "lambda_end": self.lambda_end,
            "unit": self.unit,
            "hidden_period": self.hidden_period,
            "custom_allowed": self.custom_allowed,
        }

    def initial_state(self) -> ScheduleState:
        lang = self._language_for_index(0)
        return ScheduleState(current_language=lang)

    def _language_for_index(self, index: int) -> str | None:
        if self.type in {"none", "unconstrained"}:
            return None
        if self.type == "cyclic":
            return str(self.pattern[index % len(self.pattern)]["language"])
        if self.type == "hidden_periodic":
            period = self.hidden_period or max(1, len(self.pattern))
            slot = (index // 1) % period
            return str(self.pattern[slot % len(self.pattern)]["language"])
        if self.type in {"random", "probabilistic", "random_block"}:
            return self.languages[0]
        if self.type == "monolingual":
            return str(self.pattern[0]["language"]) if self.pattern else self.languages[0]
        return str(self.pattern[0]["language"]) if self.pattern else None

    def block_length(self, lang_index: int) -> int:
        if not self.pattern:
            return 1
        item = self.pattern[lang_index % len(self.pattern)]
        if self.type == "random_block":
            lo = int(item.get("min_tokens", 1))
            hi = int(item.get("max_tokens", max(lo, 4)))
            return self._rng.randint(lo, hi)
        return int(item.get("tokens", item.get("words", item.get("units", 1))))

    def strength_at(self, step: int, default: float = 0.0) -> float:
        if self.lambda_start is None and self.lambda_end is None:
            return default
        start = 0.0 if self.lambda_start is None else float(self.lambda_start)
        end = start if self.lambda_end is None else float(self.lambda_end)
        horizon = max(1, self.disable_after or 64)
        t = min(1.0, step / horizon)
        return start + (end - start) * t

    def required_language(self, state: ScheduleState) -> str | None:
        if state.disabled:
            return None
        if self.disable_after is not None and state.step >= self.disable_after:
            return None
        if self.type in {"none", "unconstrained"}:
            return None
        return state.current_language

    def observe(
        self,
        state: ScheduleState,
        category: str,
        decoded: str,
        is_special: bool = False,
    ) -> ScheduleState:
        """Advance the schedule after a token is chosen."""
        state.step += 1
        state.history.append(state.current_language)
        if self.disable_after is not None and state.step >= self.disable_after:
            state.disabled = True
            state.current_language = None
            return state
        if self.type in {"none", "unconstrained"} or state.disabled:
            return state

        is_neutral = category in {"NUM", "PUNCT", "SPACE", "SPECIAL"} or is_special
        advances = True
        if is_neutral and self.neutral_tokens == "free":
            advances = False
        if is_neutral and self.neutral_tokens == "strict" and not is_special:
            # Strict mode still consumed a step of the required script; count it.
            advances = True

        boundary = self._is_boundary(decoded, category)
        if self.unit == "token":
            if advances:
                state.tokens_in_block += 1
        elif self.unit in {"word", "sentence", "comma", "paragraph"}:
            if boundary:
                state.words_in_block += 1
            if advances and self.unit == "word" and not boundary:
                # Subtokens inside a word do not finish the unit.
                pass
        else:
            if advances:
                state.tokens_in_block += 1

        if self._block_complete(state, boundary):
            self._switch(state)
        return state

    def _is_boundary(self, decoded: str, category: str) -> bool:
        text = decoded or ""
        if self.unit == "token":
            return True
        if self.unit == "comma":
            return any(ch in text for ch in ",，、")
        if self.unit == "sentence":
            return any(ch in text for ch in ".!?。！？")
        if self.unit == "paragraph":
            return "\n\n" in text or text.endswith("\n")
        # word: whitespace, punctuation, or a new leading-space token / CJK char.
        if category in {"SPACE", "PUNCT"}:
            return True
        if text[:1].isspace():
            return True
        if any("\u4e00" <= ch <= "\u9fff" for ch in text):
            return True
        return False

    def _block_complete(self, state: ScheduleState, boundary: bool) -> bool:
        target = self.block_length(state.lang_index)
        if self.unit == "token":
            return state.tokens_in_block >= target
        if not boundary:
            return False
        return state.words_in_block >= target

    def _switch(self, state: ScheduleState) -> None:
        prev = state.current_language
        state.tokens_in_block = 0
        state.words_in_block = 0
        if self.type == "cyclic":
            state.lang_index += 1
            state.current_language = str(self.pattern[state.lang_index % len(self.pattern)]["language"])
        elif self.type == "monolingual":
            state.current_language = prev
        elif self.type == "random":
            state.current_language = self._rng.choice(self.languages)
        elif self.type == "probabilistic":
            if self._rng.random() < self.switch_prob:
                choices = [lang for lang in self.languages if lang != prev] or self.languages
                state.current_language = self._rng.choice(choices)
        elif self.type == "random_block":
            state.lang_index += 1
            choices = [lang for lang in self.languages if lang != prev] or self.languages
            state.current_language = self._rng.choice(choices)
        elif self.type == "hidden_periodic":
            state.lang_index += 1
            state.current_language = str(self.pattern[state.lang_index % len(self.pattern)]["language"])
        elif self.type == "matched_random":
            # Same switch count as cyclic: switch every block, random language with replacement constraints.
            state.lang_index += 1
            choices = [lang for lang in self.languages if lang != prev] or self.languages
            state.current_language = self._rng.choice(choices)
        if state.current_language != prev:
            state.switches += 1


def parse_schedule(data: dict[str, Any] | None) -> LanguageSchedule:
    data = data or {"type": "none", "pattern": []}
    schedule = data.get("schedule", data)
    return LanguageSchedule(
        type=str(schedule.get("type", "none")),
        pattern=list(schedule.get("pattern") or []),
        neutral_tokens=str(data.get("neutral_tokens", schedule.get("neutral_tokens", "free"))),
        seed=int(schedule.get("seed", data.get("seed", 42))),
        switch_prob=float(schedule.get("switch_prob", 0.5)),
        languages=list(schedule.get("languages") or ["RU", "ZH", "EN"]),
        disable_after=schedule.get("disable_after", data.get("disable_after")),
        lambda_start=schedule.get("lambda_start"),
        lambda_end=schedule.get("lambda_end"),
        unit=str(schedule.get("unit", "token")),
        hidden_period=schedule.get("hidden_period"),
        custom_allowed=schedule.get("custom_allowed"),
    )


def cyclic_pattern(languages: list[str], block: int) -> list[dict[str, Any]]:
    return [{"language": lang, "tokens": block} for lang in languages]
