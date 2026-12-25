from __future__ import annotations

from src.vocabulary.han import is_han


def segment_chars(text: str) -> list[str]:
    return list(text)


def segment_words(text: str, method: str = "jieba") -> list[str]:
    if method == "chars":
        return [ch for ch in text if not ch.isspace()]
    if method == "fmm":
        return _forward_max_match(text)
    try:
        import jieba

        return [w for w in jieba.lcut(text) if w.strip()]
    except Exception:
        return _forward_max_match(text)


def _forward_max_match(text: str, max_len: int = 4) -> list[str]:
    # Fallback segmenter used as an alternative check; dictionary-free longest Han runs split greedily by length.
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if not is_han(ch):
            if not ch.isspace():
                out.append(ch)
            i += 1
            continue
        j = i
        while j < len(text) and is_han(text[j]):
            j += 1
        run = text[i:j]
        k = 0
        while k < len(run):
            take = min(max_len, len(run) - k)
            # prefer 2-char words when possible
            if take >= 2:
                out.append(run[k : k + 2])
                k += 2
            else:
                out.append(run[k])
                k += 1
        i = j
    return out
