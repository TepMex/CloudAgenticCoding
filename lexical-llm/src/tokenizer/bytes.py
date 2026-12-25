from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=1)
def unicode_to_byte_map() -> dict[str, int]:
    bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) + list(range(ord("®"), ord("ÿ") + 1))
    cs = bs[:]
    n = 0
    for b in range(2**8):
        if b not in bs:
            bs.append(b)
            cs.append(2**8 + n)
            n += 1
    return {chr(c): b for b, c in zip(bs, cs)}


def token_raw_to_bytes(raw: str) -> bytes:
    if not raw:
        return b""
    if raw.startswith("<|") and raw.endswith("|>"):
        return b""
    mapping = unicode_to_byte_map()
    try:
        return bytes(mapping[ch] for ch in raw)
    except KeyError:
        return raw.encode("utf-8", errors="surrogatepass")


def special_ids(tokenizer) -> set[int]:
    ids = set(int(i) for i in (getattr(tokenizer, "all_special_ids", None) or []))
    for value in (tokenizer.bos_token_id, tokenizer.eos_token_id, tokenizer.pad_token_id, tokenizer.unk_token_id):
        if value is not None:
            ids.add(int(value))
    for token in ("<|im_end|>", "<|endoftext|>", "<|im_start|>"):
        idx = tokenizer.convert_tokens_to_ids(token)
        if isinstance(idx, int) and idx >= 0:
            ids.add(idx)
    return ids


def eos_ids(tokenizer) -> set[int]:
    ids: set[int] = set()
    if tokenizer.eos_token_id is not None:
        ids.add(int(tokenizer.eos_token_id))
    extra = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if isinstance(extra, int) and extra >= 0:
        ids.add(extra)
    end = tokenizer.convert_tokens_to_ids("<|endoftext|>")
    if isinstance(end, int) and end >= 0:
        ids.add(end)
    return ids
