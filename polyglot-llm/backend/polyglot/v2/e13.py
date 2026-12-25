from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from polyglot.paths import DATASETS
from polyglot.v2.context import ContextV2, n_plan, save_experiment
from polyglot.v2.datasets import load_natural, load_synthetic, take_suite
from polyglot.v2.generate_util import generate_text
from polyglot.v2.stats import hypothesis_status
from polyglot.v2.zh_mask import WordTrie, character_mask, han_chars, unknown_han_leak, word_mask


def load_default_lexicon() -> dict[str, Any]:
    hsk = json.loads((DATASETS / "hsk_mini.json").read_text(encoding="utf-8"))
    words = list(hsk.get("words") or [])
    chars = sorted({ch for w in words for ch in w})
    return {"source": hsk.get("source"), "words": words, "chars": chars}


def simplify_prompt(text: str) -> str:
    return (
        "请用简单的中文改写下面的文本，保留事实，不要使用俄语或英语。\n"
        f"原文：{text}\n"
        "简单中文："
    )


def qa_score(ctx: ContextV2, simplified: str, qa: list) -> dict[str, Any]:
    hits = []
    for question, gold in qa:
        ans = generate_text(
            ctx,
            f"根据下面的短文回答问题，只写答案。\n短文：{simplified}\n问题：{question}",
            max_new_tokens=16,
        )
        hits.append({"q": question, "gold": gold, "pred": ans.text, "ok": gold in (ans.text or "")})
    acc = sum(1.0 if h["ok"] else 0.0 for h in hits) / max(len(hits), 1)
    return {"accuracy": acc, "items": hits}


def lexical_stats(text: str, words: list[str], chars: set[str]) -> dict[str, Any]:
    trie = WordTrie(words)
    segs = trie.segment_longest(text)
    known_words = [s for s in segs if trie.is_word(s)]
    han = han_chars(text)
    known_han = [ch for ch in han if ch in chars]
    unk_words = [s for s in segs if not trie.is_word(s) and any("\u4e00" <= c <= "\u9fff" for c in s)]
    return {
        "known_word_share": (len(known_words) / len(segs)) if segs else None,
        "known_char_share": (len(known_han) / len(han)) if han else None,
        "n_unknown_words": len(set(unk_words)),
        "n_chars": len(text),
        "unknown_han_leak": unknown_han_leak(text, chars),
    }


def run_e13(ctx: ContextV2) -> dict[str, Any]:
    t0 = time.perf_counter()
    synth = load_synthetic("E13_zh.jsonl")
    natural = load_natural("wiki_zh.jsonl")
    plan = n_plan(ctx, len(synth), generative=True)
    rows = take_suite(synth, plan["n_actual"], seed=ctx.seed, prefer_split="holdout")
    lex = load_default_lexicon()
    chars = set(lex["chars"])
    words = lex["words"]
    trie = WordTrie(words)
    device = ctx.masks.device
    char_allowed = character_mask(ctx.records, ctx.masks.vocab_size, chars, device)
    word_allowed = word_mask(ctx.records, ctx.masks.vocab_size, trie, device)
    # Forbid RU/EN content tokens.
    zh_only_char = char_allowed.clone()
    zh_only_word = word_allowed.clone()
    max_new = 48 if ctx.device_name == "cpu" else 96
    results = []
    for row in rows:
        original = row["text"]
        free = generate_text(ctx, simplify_prompt(original), max_new_tokens=max_new)
        hard_char = generate_text(ctx, simplify_prompt(original), max_new_tokens=max_new, allowed_override=zh_only_char)
        hard_word = generate_text(ctx, simplify_prompt(original), max_new_tokens=max_new, allowed_override=zh_only_word)
        qa_orig = qa_score(ctx, original, row["qa"]) if row.get("qa") else {"accuracy": None}
        qa_free = qa_score(ctx, free.text, row["qa"]) if row.get("qa") else {"accuracy": None}
        qa_char = qa_score(ctx, hard_char.text, row["qa"]) if row.get("qa") else {"accuracy": None}
        results.append(
            {
                "sample_id": row["sample_id"],
                "group_id": row["group_id"],
                "original": original,
                "free": free.text,
                "hard_char": hard_char.text,
                "hard_word": hard_word.text,
                "lex_free": lexical_stats(free.text, words, chars),
                "lex_char": lexical_stats(hard_char.text, words, chars),
                "lex_word": lexical_stats(hard_word.text, words, chars),
                "qa_original": qa_orig["accuracy"],
                "qa_free": qa_free["accuracy"],
                "qa_char": qa_char["accuracy"],
                "char_leak": lexical_stats(hard_char.text, words, chars)["unknown_han_leak"],
            }
        )
    mean_qa_char = sum((r["qa_char"] or 0) for r in results) / max(len(results), 1)
    leak_n = sum(len(r["char_leak"]) for r in results)
    status = hypothesis_status(
        n_independent=len({r["group_id"] for r in results}),
        suite=ctx.suite,
        effect=mean_qa_char,
        ci_low=None,
        minimum_effect=0.50,
        direction="greater",
    )
    natural_preview = []
    if natural:
        for row in natural[: min(2, len(natural))]:
            gen = generate_text(ctx, simplify_prompt(row["text"][:240]), max_new_tokens=max_new, allowed_override=zh_only_char)
            natural_preview.append({"sample_id": row["sample_id"], "title": row.get("title"), "simplified": gen.text, "lex": lexical_stats(gen.text, words, chars)})
    payload = {
        "experiment_id": "E13v2",
        "protocol": "v2.0",
        "model_id": ctx.loaded.model_id,
        "suite": ctx.suite,
        "n_plan": plan,
        "lexicon": {"source": lex["source"], "n_words": len(words), "n_chars": len(chars), "chars": sorted(chars), "words": words},
        "modes_run": ["B_free_zh_prompt", "D_hard_char", "E_hard_word"],
        "modes_requested": list("ABCDEFGHIJK"),
        "synthetic": {
            "n": len(results),
            "mean_qa_original": sum((r["qa_original"] or 0) for r in results) / max(len(results), 1),
            "mean_qa_free": sum((r["qa_free"] or 0) for r in results) / max(len(results), 1),
            "mean_qa_char_mask": mean_qa_char,
            "unknown_han_leak_total": leak_n,
            "examples": results[:5],
        },
        "natural_wikipedia_preview": natural_preview,
        "hypothesis_status": status,
        "metrics": {"qa_char_mask": mean_qa_char, "leak_total": leak_n},
        "elapsed_s": time.perf_counter() - t0,
        "notes": "Answer language is Chinese. Builtin mini lexicon is not an official HSK dump. Soft masks, unknown-rate caps, and full vocab-size grid remain available for GPU. QA is asked in a separate context from the simplified text.",
        "provenance": ctx.provenance,
        "preliminary": True,
    }
    save_experiment("E13v2", payload)
    return payload
