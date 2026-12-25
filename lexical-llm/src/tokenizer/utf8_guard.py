from __future__ import annotations

from dataclasses import dataclass

from src.tokenizer.bytes import token_raw_to_bytes
from src.vocabulary.han import is_han
from src.vocabulary.trie import CharTrie


class Utf8Error(ValueError):
    pass


def split_complete_utf8(buf: bytes) -> tuple[str, bytes]:
    """Decode a complete UTF-8 prefix; return (text, remainder). Raise on invalid bytes."""
    i = 0
    chars: list[str] = []
    n = len(buf)
    while i < n:
        b0 = buf[i]
        if b0 <= 0x7F:
            chars.append(chr(b0))
            i += 1
            continue
        if 0xC2 <= b0 <= 0xDF:
            need = 2
        elif 0xE0 <= b0 <= 0xEF:
            need = 3
        elif 0xF0 <= b0 <= 0xF4:
            need = 4
        else:
            raise Utf8Error("invalid utf-8 lead byte")
        if i + need > n:
            prefix = buf[i:]
            _assert_valid_prefix(prefix)
            return "".join(chars), prefix
        chunk = buf[i : i + need]
        try:
            chars.append(chunk.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise Utf8Error("invalid utf-8 sequence") from exc
        i += need
    return "".join(chars), b""


def _assert_valid_prefix(prefix: bytes) -> None:
    if not prefix:
        return
    b0 = prefix[0]
    if b0 <= 0x7F:
        return
    if 0xC2 <= b0 <= 0xDF:
        need = 2
    elif 0xE0 <= b0 <= 0xEF:
        need = 3
    elif 0xF0 <= b0 <= 0xF4:
        need = 4
    else:
        raise Utf8Error("invalid utf-8 prefix")
    if len(prefix) > need:
        raise Utf8Error("prefix longer than code point")
    for cont in prefix[1:]:
        if not (0x80 <= cont <= 0xBF):
            raise Utf8Error("invalid utf-8 continuation")
    # Overlong / range checks for already-present continuations.
    if b0 == 0xE0 and len(prefix) > 1 and prefix[1] < 0xA0:
        raise Utf8Error("overlong utf-8")
    if b0 == 0xED and len(prefix) > 1 and prefix[1] >= 0xA0:
        raise Utf8Error("utf-16 surrogate")
    if b0 == 0xF0 and len(prefix) > 1 and prefix[1] < 0x90:
        raise Utf8Error("overlong utf-8")
    if b0 == 0xF4 and len(prefix) > 1 and prefix[1] >= 0x90:
        raise Utf8Error("code point out of range")


def allowed_utf8_prefixes(allowed_chars: set[str]) -> set[bytes]:
    prefixes: set[bytes] = {b""}
    for ch in allowed_chars:
        encoded = ch.encode("utf-8")
        for i in range(1, len(encoded)):
            prefixes.add(encoded[:i])
    return prefixes


@dataclass
class GuardDecision:
    ok: bool
    text: str
    pending: bytes
    unknown_han: list[str]
    produced_han: list[str]


class Utf8Guard:
    """Byte-level constraint: a forbidden Han character cannot be assembled from fragments."""

    def __init__(
        self,
        token_bytes: list[bytes],
        known_characters: set[str],
        protected_terms: set[str] | None = None,
        unrestricted: bool = False,
        extra_allowed_chars: set[str] | None = None,
    ) -> None:
        self.token_bytes = token_bytes
        self.known_characters = set(known_characters)
        self.protected_terms = set(protected_terms or [])
        self.unrestricted = unrestricted
        self.protected_trie = CharTrie(self.protected_terms)
        extra = set(extra_allowed_chars or [])
        # Non-Han characters that may appear in simplified Chinese output.
        self.allowed_non_han_complete = extra
        self._allowed_prefixes_cache: dict[str, set[bytes]] = {}

    def _allowed_chars_for_completion(self) -> set[str]:
        # Prefix viability uses known characters plus every character that appears in a protected term.
        # Individual protected characters are NOT globally allowed; the trie check happens after decode.
        chars = set(self.known_characters)
        for term in self.protected_terms:
            chars.update(term)
        # Always allow ASCII and common punctuation to complete.
        for code in list(range(0x20, 0x7F)) + [0x0A, 0x09]:
            chars.add(chr(code))
        for ch in "，。！？；：、“”‘’（）【】《》—…·「」『』、 　":
            chars.add(ch)
        return chars

    def viable_pending(self, pending: bytes) -> bool:
        if not pending:
            return True
        try:
            _assert_valid_prefix(pending)
        except Utf8Error:
            return False
        allowed = self._allowed_chars_for_completion()
        prefixes = allowed_utf8_prefixes(allowed)
        return pending in prefixes

    def check_text(self, text: str, history: str) -> tuple[bool, list[str]]:
        if self.unrestricted:
            return True, []
        combined = history + text
        unknown: list[str] = []
        i = 0
        while i < len(combined):
            # Prefer consuming a protected term if it starts here or is already in progress.
            prefix = self.protected_trie.longest_prefix(combined, i)
            if prefix:
                i += len(prefix)
                continue
            # If we are in the middle of a protected term that started earlier, longest_prefix from i may fail;
            # scan a short window backward.
            consumed = self._consume_protected_window(combined, i)
            if consumed:
                i += consumed
                continue
            ch = combined[i]
            if is_han(ch) and ch not in self.known_characters:
                # Count only newly produced unknowns, but reject if any unknown remains after protected stripping.
                if i >= len(history):
                    unknown.append(ch)
                elif ch not in self.known_characters:
                    unknown.append(ch)
            i += 1
        # Recompute unknown only on the newly produced suffix after stripping protected terms from the full string.
        stripped_unknown = self.unknown_after_protected(combined)
        new_unknown = []
        # Any unknown in the full output is a violation for hard constraints.
        return (len(stripped_unknown) == 0), stripped_unknown

    def _consume_protected_window(self, text: str, i: int) -> int:
        for term in self.protected_terms:
            for start in range(max(0, i - len(term) + 1), i + 1):
                if text.startswith(term, start) and start <= i < start + len(term):
                    return start + len(term) - i
        return 0

    def unknown_after_protected(self, text: str) -> list[str]:
        if self.unrestricted:
            return []
        stripped = text
        for term in sorted(self.protected_terms, key=len, reverse=True):
            stripped = stripped.replace(term, "")
        return [ch for ch in stripped if is_han(ch) and ch not in self.known_characters]

    def history_is_closed(self, history: str) -> bool:
        """True when the next token can be judged without re-checking protected prefixes."""
        if self.unrestricted or not history:
            return True
        # Leftover unknown characters from earlier soft-mask steps do not change
        # whether the next complete token is legal. Only an unfinished protected
        # prefix makes the empty-history cache unsafe.
        for term in self.protected_terms:
            for length in range(1, len(term)):
                if history.endswith(term[:length]):
                    return False
        return True

    def simulate(self, pending: bytes, token_id: int, history: str) -> GuardDecision:
        raw = self.token_bytes[token_id] if 0 <= token_id < len(self.token_bytes) else b""
        try:
            text, new_pending = split_complete_utf8(pending + raw)
        except Utf8Error:
            return GuardDecision(False, "", pending, [], [])
        if new_pending and not self.viable_pending(new_pending):
            return GuardDecision(False, text, new_pending, [], [ch for ch in text if is_han(ch)])
        ok, unknown = self.check_text(text, history)
        produced = [ch for ch in text if is_han(ch)]
        combined = history + text
        if not ok and self._only_protected_progress(combined, unknown):
            return GuardDecision(True, text, new_pending, [], produced)
        if not ok:
            return GuardDecision(False, text, new_pending, unknown, produced)
        return GuardDecision(True, text, new_pending, [], produced)

    def _only_protected_progress(self, combined: str, unknown: list[str]) -> bool:
        if not unknown or not self.protected_terms:
            return False
        stripped = combined
        for term in sorted(self.protected_terms, key=len, reverse=True):
            stripped = stripped.replace(term, "")
        # Allow an unfinished prefix of a protected term at the end of the string.
        for term in self.protected_terms:
            for length in range(1, len(term)):
                prefix = term[:length]
                if stripped.endswith(prefix):
                    stripped = stripped[: -length]
                    break
        leftover = [ch for ch in stripped if is_han(ch) and ch not in self.known_characters]
        return leftover == []

    def token_unknown_count(self, token_id: int) -> tuple[int, int]:
        raw = self.token_bytes[token_id] if 0 <= token_id < len(self.token_bytes) else b""
        try:
            text, pending = split_complete_utf8(raw)
        except Utf8Error:
            return 0, 0
        if pending:
            return 0, 0
        han = [ch for ch in text if is_han(ch)]
        unknown = [ch for ch in han if ch not in self.known_characters and not self._char_only_in_protected(ch, text)]
        # Soft penalties count unknown han even inside protected terms? Protected terms should not be penalized.
        unknown = self.unknown_after_protected(text)
        return len(unknown), len(han)

    def _char_only_in_protected(self, ch: str, text: str) -> bool:
        return any(ch in term and term in text for term in self.protected_terms)


def build_token_bytes(tokenizer, vocab_size: int) -> list[bytes]:
    out: list[bytes] = []
    for token_id in range(vocab_size):
        raw = tokenizer.convert_ids_to_tokens(token_id)
        if raw is None:
            raw = ""
        if not isinstance(raw, str):
            raw = str(raw)
        out.append(token_raw_to_bytes(raw))
    return out
