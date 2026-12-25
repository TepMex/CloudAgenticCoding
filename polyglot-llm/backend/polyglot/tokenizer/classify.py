from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass, field

CATEGORIES = (
    "RU",
    "ZH",
    "EN",
    "NUM",
    "PUNCT",
    "SPACE",
    "MIXED",
    "BYTE",
    "SPECIAL",
    "OTHER",
)

NEUTRAL_CATEGORIES = frozenset({"NUM", "PUNCT", "SPACE", "SPECIAL"})
LANGUAGE_CATEGORIES = frozenset({"RU", "ZH", "EN"})


def _is_cyrillic(ch: str) -> bool:
    code = ord(ch)
    return 0x0400 <= code <= 0x052F or 0x2DE0 <= code <= 0x2DFF or 0xA640 <= code <= 0xA69F


def _is_han(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0x20000 <= code <= 0x2A6DF
        or 0xF900 <= code <= 0xFAFF
    )


def _is_latin(ch: str) -> bool:
    if "A" <= ch <= "Z" or "a" <= ch <= "z":
        return True
    code = ord(ch)
    return 0x00C0 <= code <= 0x024F or 0x1E00 <= code <= 0x1EFF


def _is_byte_piece(raw: str, decoded: str) -> bool:
    if raw.startswith("<0x") and raw.endswith(">"):
        return True
    if "\ufffd" in decoded:
        return True
    # Byte-level BPE leftovers that are not valid standalone text.
    if decoded == "" and raw not in {"", "<s>", "</s>"}:
        try:
            raw.encode("utf-8")
        except UnicodeEncodeError:
            return True
    return False


@dataclass
class TokenRecord:
    id: int
    raw: str
    decoded: str
    category: str
    n_chars: int
    n_bytes: int
    leading_space: bool
    standalone_ok: bool
    categories: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def classify_text(text: str) -> tuple[str, list[str]]:
    if text == "":
        return "OTHER", ["OTHER"]
    flags = {
        "RU": False,
        "ZH": False,
        "EN": False,
        "NUM": False,
        "PUNCT": False,
        "SPACE": False,
        "OTHER": False,
    }
    for ch in text:
        if ch.isspace():
            flags["SPACE"] = True
        elif ch.isdigit():
            flags["NUM"] = True
        elif _is_cyrillic(ch):
            flags["RU"] = True
        elif _is_han(ch):
            flags["ZH"] = True
        elif _is_latin(ch):
            flags["EN"] = True
        elif unicodedata.category(ch).startswith("P") or unicodedata.category(ch).startswith("S"):
            flags["PUNCT"] = True
        else:
            flags["OTHER"] = True

    present = [name for name, hit in flags.items() if hit]
    scripts = [name for name in ("RU", "ZH", "EN") if flags[name]]
    if len(scripts) > 1:
        return "MIXED", present
    if len(scripts) == 1:
        extra = [name for name in present if name not in scripts and name != "SPACE"]
        if extra:
            # Script plus digits/punct still belongs to the script for masking,
            # but the multi-category list records the mixture.
            return scripts[0], present
        return scripts[0], present
    if flags["SPACE"] and not any(flags[k] for k in ("NUM", "PUNCT", "OTHER", "RU", "ZH", "EN")):
        return "SPACE", present
    if flags["NUM"] and not any(flags[k] for k in ("PUNCT", "OTHER")):
        return "NUM", present
    if flags["PUNCT"] and not flags["OTHER"] and not flags["NUM"]:
        return "PUNCT", present
    if flags["NUM"] and flags["PUNCT"] and not flags["OTHER"]:
        return "MIXED", present
    return "OTHER", present or ["OTHER"]


def classify_token(
    token_id: int,
    raw: str,
    decoded: str,
    special_ids: set[int],
) -> TokenRecord:
    leading_space = decoded.startswith(" ") or raw.startswith("Ġ") or raw.startswith("▁")
    standalone_ok = True
    categories: list[str]
    if token_id in special_ids or (raw.startswith("<|") and raw.endswith("|>")):
        category = "SPECIAL"
        categories = ["SPECIAL"]
        standalone_ok = True
    elif _is_byte_piece(raw, decoded):
        category = "BYTE"
        categories = ["BYTE"]
        standalone_ok = False
    else:
        category, categories = classify_text(decoded if decoded != "" else raw)
        try:
            decoded.encode("utf-8")
        except UnicodeEncodeError:
            standalone_ok = False
            category = "BYTE"
            categories = ["BYTE"]
        if "\ufffd" in decoded:
            standalone_ok = False
    text = decoded if decoded != "" else raw
    return TokenRecord(
        id=token_id,
        raw=raw,
        decoded=decoded,
        category=category,
        n_chars=len(text),
        n_bytes=len(text.encode("utf-8", errors="replace")),
        leading_space=leading_space,
        standalone_ok=standalone_ok,
        categories=categories,
    )


def language_of_category(category: str) -> str:
    if category in LANGUAGE_CATEGORIES:
        return category
    if category in NEUTRAL_CATEGORIES:
        return "NEUTRAL"
    return "OTHER"
