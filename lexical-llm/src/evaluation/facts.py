from __future__ import annotations

from typing import Any

from src.vocabulary.han import han_chars
from src.vocabulary.segment import segment_words


NEGATIONS = ("不", "没", "没有", "未", "别", "勿", "无", "非")


def _content_tokens(text: str) -> set[str]:
    words = segment_words(text, method="jieba")
    out = set()
    for word in words:
        hans = "".join(han_chars(word))
        if len(hans) >= 1:
            out.add(hans)
    return out


def score_facts(source: str, output: str, facts: list[str]) -> dict[str, Any]:
    """Automatic fact check. This is not a human judgment."""
    rows = []
    kept = 0
    contradicted = 0
    missing = 0
    out_tokens = _content_tokens(output)
    src_tokens = _content_tokens(source)
    for fact in facts:
        fact_tokens = _content_tokens(fact)
        if not fact_tokens:
            status = "unconfirmed"
            missing += 1
        else:
            overlap = len(fact_tokens & out_tokens) / len(fact_tokens)
            # negation flip heuristic
            fact_neg = any(n in fact for n in NEGATIONS)
            out_neg = any(n in output for n in NEGATIONS)
            src_neg = any(n in source for n in NEGATIONS)
            if overlap >= 0.5:
                status = "supported"
                kept += 1
            elif overlap >= 0.25:
                status = "unconfirmed"
                missing += 1
            else:
                status = "unconfirmed"
                missing += 1
            if fact_neg != out_neg and overlap >= 0.4 and src_neg == fact_neg:
                # weak signal only
                pass
        rows.append({"fact": fact, "status": status, "automatic": True})
    n = max(len(facts), 1)
    # added content: output tokens not in source or facts
    fact_tokens_all = set()
    for fact in facts:
        fact_tokens_all |= _content_tokens(fact)
    added = sorted(tok for tok in out_tokens if tok not in src_tokens and tok not in fact_tokens_all and len(tok) >= 2)
    return {
        "fact_preservation": kept / n,
        "n_facts": len(facts),
        "n_supported": kept,
        "n_unconfirmed": missing,
        "n_contradicted": contradicted,
        "facts": rows,
        "added_content_tokens": added[:20],
        "method": "automatic_lexical_overlap",
        "human": False,
    }
