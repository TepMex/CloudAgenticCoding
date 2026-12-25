from __future__ import annotations

from dataclasses import asdict, dataclass

from src.tokenizer.bytes import special_ids, token_raw_to_bytes
from src.tokenizer.utf8_guard import Utf8Error, split_complete_utf8
from src.vocabulary.han import is_cjk_punct, is_han

CATEGORIES = (
    "HAN_ONE",
    "HAN_MANY",
    "HAN_PUNCT",
    "NUM",
    "LATIN",
    "PUNCT",
    "SPACE",
    "SPECIAL",
    "UTF8_INCOMPLETE",
    "OTHER",
)


@dataclass
class TokenRecord:
    id: int
    raw: str
    decoded: str
    category: str
    n_bytes: int
    n_han: int
    incomplete_utf8: bool
    bytes_hex: str

    def to_dict(self) -> dict:
        return asdict(self)


def classify_decoded(text: str, incomplete: bool, special: bool) -> str:
    if special:
        return "SPECIAL"
    if incomplete:
        return "UTF8_INCOMPLETE"
    if text == "":
        return "OTHER"
    han = [ch for ch in text if is_han(ch)]
    if han:
        others = [ch for ch in text if not is_han(ch) and not ch.isspace()]
        if others:
            return "HAN_PUNCT"
        return "HAN_ONE" if len(han) == 1 else "HAN_MANY"
    if text.isspace():
        return "SPACE"
    if all(ch.isdigit() for ch in text):
        return "NUM"
    if all(("A" <= ch <= "Z") or ("a" <= ch <= "z") for ch in text):
        return "LATIN"
    if all(is_cjk_punct(ch) or (not ch.isalnum() and not is_han(ch)) for ch in text):
        return "PUNCT"
    return "OTHER"


def classify_vocab(tokenizer) -> list[TokenRecord]:
    special = special_ids(tokenizer)
    vocab_size = max(int(getattr(tokenizer, "vocab_size", 0) or 0), len(tokenizer))
    max_id = max([vocab_size - 1, *special, len(tokenizer) - 1])
    records: list[TokenRecord] = []
    for token_id in range(max_id + 1):
        raw = tokenizer.convert_ids_to_tokens(token_id)
        if raw is None:
            raw = ""
        if not isinstance(raw, str):
            raw = str(raw)
        decoded = tokenizer.decode([token_id], skip_special_tokens=False, clean_up_tokenization_spaces=False)
        raw_bytes = token_raw_to_bytes(raw)
        incomplete = False
        text = decoded
        if token_id not in special:
            try:
                text, pending = split_complete_utf8(raw_bytes)
                incomplete = bool(pending) or ("\ufffd" in decoded)
            except Utf8Error:
                incomplete = True
                text = decoded
        category = classify_decoded(text if not incomplete else "", incomplete, token_id in special)
        records.append(
            TokenRecord(
                id=token_id,
                raw=raw,
                decoded=decoded,
                category=category,
                n_bytes=len(raw_bytes),
                n_han=sum(1 for ch in text if is_han(ch)),
                incomplete_utf8=incomplete,
                bytes_hex=raw_bytes.hex(),
            )
        )
    return records
