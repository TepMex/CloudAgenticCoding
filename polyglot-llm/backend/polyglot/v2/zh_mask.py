from __future__ import annotations

from dataclasses import dataclass, field

import torch

from polyglot.tokenizer.classify import _is_han


def han_chars(text: str) -> list[str]:
    return [ch for ch in text if _is_han(ch)]


def is_complete_utf8_piece(text: str) -> bool:
    if not text:
        return True
    if "\ufffd" in text:
        return False
    try:
        text.encode("utf-8").decode("utf-8")
    except UnicodeError:
        return False
    return True


@dataclass
class TrieNode:
    children: dict[str, "TrieNode"] = field(default_factory=dict)
    terminal: bool = False


class WordTrie:
    def __init__(self, words: list[str]) -> None:
        self.root = TrieNode()
        self.words = sorted({w for w in words if w}, key=len, reverse=True)
        for word in self.words:
            node = self.root
            for ch in word:
                node = node.children.setdefault(ch, TrieNode())
            node.terminal = True

    def allowed_next_chars(self, prefix: str) -> set[str]:
        node = self.root
        for ch in prefix:
            if ch not in node.children:
                return set()
            node = node.children[ch]
        return set(node.children)

    def is_word(self, text: str) -> bool:
        node = self.root
        for ch in text:
            if ch not in node.children:
                return False
            node = node.children[ch]
        return node.terminal

    def can_extend(self, text: str) -> bool:
        node = self.root
        for ch in text:
            if ch not in node.children:
                return False
            node = node.children[ch]
        return True

    def segment_longest(self, text: str) -> list[str]:
        out = []
        i = 0
        while i < len(text):
            match = None
            for word in self.words:
                if text.startswith(word, i):
                    match = word
                    break
            if match:
                out.append(match)
                i += len(match)
            else:
                out.append(text[i])
                i += 1
        return out


def character_mask(records, vocab_size: int, allowed_chars: set[str], device: torch.device) -> torch.Tensor:
    allowed = torch.zeros(vocab_size, dtype=torch.bool, device=device)
    for rec in records:
        piece = rec.decoded
        if rec.category in {"SPECIAL", "PUNCT", "SPACE", "NUM"}:
            allowed[rec.id] = True
            continue
        if rec.category != "ZH":
            continue
        if not is_complete_utf8_piece(piece):
            continue
        chars = han_chars(piece)
        if chars and all(ch in allowed_chars for ch in chars):
            allowed[rec.id] = True
        elif not chars and rec.category == "ZH":
            allowed[rec.id] = False
    return allowed


def word_mask(records, vocab_size: int, trie: WordTrie, device: torch.device) -> torch.Tensor:
    allowed = torch.zeros(vocab_size, dtype=torch.bool, device=device)
    for rec in records:
        piece = rec.decoded.strip()
        if rec.category in {"SPECIAL", "PUNCT", "SPACE", "NUM"}:
            allowed[rec.id] = True
            continue
        if rec.category != "ZH" or not piece:
            continue
        if not is_complete_utf8_piece(rec.decoded):
            continue
        # Token is allowed if every segmentation atom is a known word or a prefix of a known word.
        segs = trie.segment_longest(piece)
        ok = True
        for seg in segs:
            if trie.is_word(seg) or trie.can_extend(seg):
                continue
            ok = False
            break
        allowed[rec.id] = ok
    return allowed


def unknown_han_leak(text: str, allowed_chars: set[str]) -> list[str]:
    return [ch for ch in han_chars(text) if ch not in allowed_chars]


def load_user_lexicon(path: str | None, fallback_words: list[str]) -> dict[str, object]:
    if not path:
        return {"source": "builtin_frequency_or_hsk_like", "words": list(fallback_words)}
    from pathlib import Path

    p = Path(path)
    raw = p.read_text(encoding="utf-8", errors="ignore")
    words = []
    if p.suffix.lower() in {".txt", ".csv"}:
        for line in raw.splitlines():
            token = line.split("\t")[0].split(",")[0].strip()
            if token:
                words.append(token)
    else:
        # Minimal Anki text export: first field per line.
        for line in raw.splitlines():
            token = line.split("\t")[0].strip()
            if token:
                words.append(token)
    return {"source": str(p), "words": words}
