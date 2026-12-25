from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TrieNode:
    children: dict[str, "TrieNode"] = field(default_factory=dict)
    terminal: bool = False


class CharTrie:
    def __init__(self, words: list[str] | set[str] | None = None) -> None:
        self.root = TrieNode()
        self.words: set[str] = set()
        if words:
            for word in words:
                self.add(word)

    def add(self, word: str) -> None:
        if not word:
            return
        node = self.root
        for ch in word:
            node = node.children.setdefault(ch, TrieNode())
        node.terminal = True
        self.words.add(word)

    def longest_prefix(self, text: str, start: int = 0) -> str:
        node = self.root
        last = ""
        i = start
        matched = []
        while i < len(text) and text[i] in node.children:
            node = node.children[text[i]]
            matched.append(text[i])
            i += 1
            if node.terminal:
                last = "".join(matched)
        return last

    def is_word(self, text: str) -> bool:
        node = self.root
        for ch in text:
            if ch not in node.children:
                return False
            node = node.children[ch]
        return node.terminal

    def can_extend(self, prefix: str) -> bool:
        node = self.root
        for ch in prefix:
            if ch not in node.children:
                return False
            node = node.children[ch]
        return True

    def next_chars(self, prefix: str) -> set[str]:
        node = self.root
        for ch in prefix:
            if ch not in node.children:
                return set()
            node = node.children[ch]
        return set(node.children)
