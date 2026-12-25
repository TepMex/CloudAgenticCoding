from __future__ import annotations

from dataclasses import dataclass

import torch

from polyglot.tokenizer.classify import TokenRecord, classify_token


class FakeTokenizer:
    def __init__(self) -> None:
        pieces = [
            "<|endoftext|>",
            "<|im_end|>",
            " ",
            ".",
            "1",
            "the",
            "cat",
            "кот",
            "猫",
            "water",
            "вода",
            "水",
            "hello",
            "мир",
            "你",
            "好",
            "A",
            "Б",
            "x",
            "я",
        ]
        self.vocab = {tok: i for i, tok in enumerate(pieces)}
        self.id_to_tok = pieces
        self.vocab_size = len(pieces)
        self.eos_token_id = 0
        self.bos_token_id = None
        self.pad_token_id = 0
        self.unk_token_id = None
        self.all_special_ids = [0, 1]

    def __len__(self) -> int:
        return len(self.id_to_tok)

    def convert_ids_to_tokens(self, idx: int) -> str:
        return self.id_to_tok[idx]

    def convert_tokens_to_ids(self, tok: str) -> int:
        return self.vocab.get(tok, -1)

    def decode(self, ids, skip_special_tokens: bool = False, clean_up_tokenization_spaces: bool = False) -> str:
        out = []
        for i in ids:
            tok = self.id_to_tok[int(i)]
            if skip_special_tokens and tok.startswith("<|"):
                continue
            out.append(tok)
        return "".join(out)

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        # Greedy longest match for tests.
        ids = []
        i = 0
        pieces = sorted(self.vocab, key=len, reverse=True)
        while i < len(text):
            matched = False
            for piece in pieces:
                if piece.startswith("<|"):
                    continue
                if text.startswith(piece, i):
                    ids.append(self.vocab[piece])
                    i += len(piece)
                    matched = True
                    break
            if not matched:
                ids.append(self.vocab["x"])
                i += 1
        return ids

    def __call__(self, text: str, return_tensors: str = "pt"):
        ids = self.encode(text)
        tensor = torch.tensor([ids], dtype=torch.long)
        return {"input_ids": tensor, "attention_mask": torch.ones_like(tensor)}


@dataclass
class FakeOutput:
    logits: torch.Tensor
    past_key_values: tuple
    hidden_states: tuple | None = None


class FakeModel:
    """Prefers English 'the' unless masked; then next-best allowed token."""

    def __init__(self, vocab_size: int, prefer_id: int = 5) -> None:
        self.vocab_size = vocab_size
        self.prefer_id = prefer_id
        self.calls = 0

    def __call__(self, input_ids, use_cache=True, output_hidden_states=False, past_key_values=None, attention_mask=None):
        self.calls += 1
        batch, seq = input_ids.shape
        logits = torch.zeros(batch, seq, self.vocab_size)
        logits[..., 0] = -1.0
        logits[..., 6] = 4.0  # cat
        logits[..., 7] = 3.0  # кот
        logits[..., 8] = 2.5  # 猫
        logits[..., self.prefer_id] = 5.0
        hidden = None
        if output_hidden_states:
            hidden = tuple(torch.zeros(batch, seq, 4) for _ in range(3))
        return FakeOutput(logits=logits, past_key_values=(self.calls,), hidden_states=hidden)

    def eval(self):
        return self


def fake_records(tokenizer: FakeTokenizer) -> list[TokenRecord]:
    special = set(tokenizer.all_special_ids)
    records = []
    for i in range(len(tokenizer)):
        raw = tokenizer.convert_ids_to_tokens(i)
        decoded = tokenizer.decode([i], skip_special_tokens=False)
        records.append(classify_token(i, raw, decoded, special))
    return records
