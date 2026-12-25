from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from polyglot.paths import DATASETS, RESULTS, ensure_dirs
from polyglot.tokenizer.classify import CATEGORIES, TokenRecord, classify_token

CACHE_VERSION = 1


def _special_ids(tokenizer) -> set[int]:
    ids = set(getattr(tokenizer, "all_special_ids", []) or [])
    for value in (tokenizer.bos_token_id, tokenizer.eos_token_id, tokenizer.pad_token_id, tokenizer.unk_token_id):
        if value is not None:
            ids.add(int(value))
    return ids


def decode_token(tokenizer, token_id: int) -> str:
    try:
        return tokenizer.decode([token_id], skip_special_tokens=False, clean_up_tokenization_spaces=False)
    except Exception:
        return ""


def classify_vocab(tokenizer) -> list[TokenRecord]:
    special = _special_ids(tokenizer)
    vocab_size = int(getattr(tokenizer, "vocab_size", 0) or 0)
    # Qwen adds special tokens above vocab_size.
    max_id = max([vocab_size - 1, *special, len(tokenizer) - 1])
    records: list[TokenRecord] = []
    for token_id in range(max_id + 1):
        raw = tokenizer.convert_ids_to_tokens(token_id)
        if raw is None:
            raw = ""
        if not isinstance(raw, str):
            raw = str(raw)
        decoded = decode_token(tokenizer, token_id)
        records.append(classify_token(token_id, raw, decoded, special))
    return records


def _length_hist(values: Iterable[int]) -> dict[str, int]:
    hist: dict[str, int] = {}
    for value in values:
        key = str(value)
        hist[key] = hist.get(key, 0) + 1
    return dict(sorted(hist.items(), key=lambda kv: int(kv[0])))


def _load_wordlists() -> dict[str, set[str]]:
    path = DATASETS / "frequency_words.json"
    if not path.exists():
        return {"RU": set(), "ZH": set(), "EN": set()}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {lang: set(words) for lang, words in data.items()}


def _parallel_sentences() -> dict[str, list[str]]:
    path = DATASETS / "parallel_sentences.json"
    if not path.exists():
        return {"RU": [], "ZH": [], "EN": []}
    return json.loads(path.read_text(encoding="utf-8"))


def compute_stats(tokenizer, records: list[TokenRecord]) -> dict[str, Any]:
    counts = Counter(rec.category for rec in records)
    n = len(records)
    chars = [rec.n_chars for rec in records]
    single = sum(1 for rec in records if rec.n_chars == 1)
    standalone = sum(1 for rec in records if rec.standalone_ok)
    leading = sum(1 for rec in records if rec.leading_space)
    multi = sum(1 for rec in records if len(rec.categories) > 1)

    decoded_set = {rec.decoded.strip() for rec in records if rec.decoded.strip()}
    wordlists = _load_wordlists()
    whole_word = {}
    for lang, words in wordlists.items():
        if not words:
            whole_word[lang] = {"available": 0, "in_vocab": 0, "share": None}
            continue
        hit = sum(1 for word in words if word in decoded_set)
        whole_word[lang] = {"available": len(words), "in_vocab": hit, "share": hit / len(words)}

    sentences = _parallel_sentences()
    tokens_per_sentence = {}
    for lang, rows in sentences.items():
        if not rows:
            tokens_per_sentence[lang] = None
            continue
        lengths = [len(tokenizer.encode(text, add_special_tokens=False)) for text in rows]
        tokens_per_sentence[lang] = {
            "n": len(lengths),
            "mean": sum(lengths) / len(lengths),
            "min": min(lengths),
            "max": max(lengths),
        }

    by_cat_len = defaultdict(list)
    for rec in records:
        by_cat_len[rec.category].append(rec.n_chars)

    return {
        "cache_version": CACHE_VERSION,
        "n_tokens": n,
        "category_counts": {cat: int(counts.get(cat, 0)) for cat in CATEGORIES},
        "category_shares": {cat: (counts.get(cat, 0) / n if n else 0.0) for cat in CATEGORIES},
        "length_hist_chars": _length_hist(chars),
        "mean_chars_per_token": (sum(chars) / n) if n else 0.0,
        "single_char_share": (single / n) if n else 0.0,
        "standalone_share": (standalone / n) if n else 0.0,
        "leading_space_share": (leading / n) if n else 0.0,
        "multi_category_share": (multi / n) if n else 0.0,
        "mean_chars_by_category": {
            cat: (sum(vals) / len(vals) if vals else 0.0) for cat, vals in by_cat_len.items()
        },
        "whole_word_coverage": whole_word,
        "tokens_per_sentence": tokens_per_sentence,
        "script_label_limitation": (
            "RU/ZH/EN labels approximate language by writing system: "
            "Cyrillic, Han, and Latin. They are not a linguistic language ID."
        ),
    }


def cache_paths(model_id: str) -> tuple[Path, Path]:
    safe = model_id.replace("/", "__")
    folder = RESULTS / "tokenizer"
    return folder / f"{safe}.jsonl", folder / f"{safe}.stats.json"


def save_classification(model_id: str, records: list[TokenRecord], stats: dict[str, Any]) -> None:
    ensure_dirs()
    jsonl_path, stats_path = cache_paths(model_id)
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for rec in records:
            handle.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    # Compact browser index: id, decoded, category, n_chars.
    compact = [
        {"id": rec.id, "t": rec.decoded, "c": rec.category, "n": rec.n_chars, "raw": rec.raw}
        for rec in records
    ]
    (RESULTS / "tokenizer" / "vocab_browser.json").write_text(
        json.dumps(compact, ensure_ascii=False), encoding="utf-8"
    )


def load_classification(model_id: str) -> tuple[list[TokenRecord], dict[str, Any]] | None:
    jsonl_path, stats_path = cache_paths(model_id)
    if not jsonl_path.exists() or not stats_path.exists():
        return None
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    if stats.get("cache_version") != CACHE_VERSION:
        return None
    records = []
    with jsonl_path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            records.append(TokenRecord(**row))
    return records, stats


def analyze_tokenizer(tokenizer, model_id: str, reuse: bool = True) -> dict[str, Any]:
    if reuse:
        cached = load_classification(model_id)
        if cached is not None:
            records, stats = cached
            return {"records": records, "stats": stats, "cached": True}
    records = classify_vocab(tokenizer)
    stats = compute_stats(tokenizer, records)
    stats["model_id"] = model_id
    save_classification(model_id, records, stats)
    return {"records": records, "stats": stats, "cached": False}


def category_index(records: list[TokenRecord]) -> dict[str, list[int]]:
    index: dict[str, list[int]] = {cat: [] for cat in CATEGORIES}
    for rec in records:
        index.setdefault(rec.category, []).append(rec.id)
    return index
