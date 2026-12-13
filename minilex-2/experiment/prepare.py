"""Подготовка данных minilex-2 на основе протокола minilex-1."""

from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path

import numpy as np

from experiment.textutil import is_garbage

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CACHE = ROOT / "data" / "cache"

TARGET = 50_000
SEED = 42
VAL_SEED = 43
VAL_RATIO = 0.15


def load_frequency_dictionary() -> tuple[list[dict], dict]:
    path = RAW / "freq_dict_2011.csv"
    grouped: dict[str, dict] = {}
    with path.open(encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            lemma_raw = row["lemma"].strip()
            pos = row["pos"].strip()
            freq = float(row["freq_ipm"])
            key = lemma_raw.lower()
            item = grouped.setdefault(
                key,
                {
                    "lemma": key,
                    "freq": 0.0,
                    "pos": set(),
                    "proper_only": True,
                    "capitalized": lemma_raw[:1].isupper(),
                    "source": "freq2011",
                },
            )
            item["pos"].add(pos)
            if pos != "s.PROP" and not lemma_raw[:1].isupper():
                item["proper_only"] = False
                item["freq"] += freq
                item["capitalized"] = False
            elif pos != "s.PROP":
                item["proper_only"] = False
                item["freq"] += freq
    rows = []
    dropped_proper = 0
    dropped_garbage = 0
    for item in grouped.values():
        if item["proper_only"] or (item["capitalized"] and item["freq"] == 0):
            dropped_proper += 1
            continue
        if item["freq"] <= 0:
            dropped_proper += 1
            continue
        if is_garbage(item["lemma"]):
            dropped_garbage += 1
            continue
        rows.append(
            {
                "lemma": item["lemma"],
                "freq": item["freq"],
                "pos": sorted(item["pos"]),
                "source": "freq2011",
            }
        )
    rows.sort(key=lambda r: (-r["freq"], r["lemma"]))
    return rows, {"dropped_proper": dropped_proper, "dropped_garbage": dropped_garbage, "kept": len(rows)}


def load_vectors(needed: set[str]) -> tuple[dict[str, np.ndarray], dict]:
    path = RAW / "cc.ru.300.vec.gz"
    exact: dict[str, np.ndarray] = {}
    fallback: dict[str, np.ndarray] = {}
    seen = 0
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        fh.readline()
        for line in fh:
            seen += 1
            word, _, rest = line.partition(" ")
            low = word.lower()
            if low not in needed:
                continue
            vec = np.fromstring(rest, sep=" ", dtype=np.float32)
            if vec.shape != (300,):
                continue
            if word == low:
                exact.setdefault(low, vec)
            else:
                fallback.setdefault(low, vec)
    vectors = dict(fallback)
    vectors.update(exact)
    stats = {
        "scanned_lines": seen,
        "exact": len(exact),
        "fallback_only": sum(1 for k in fallback if k not in exact),
        "matched": len(vectors),
    }
    return vectors, stats


def lookup(vectors: dict[str, np.ndarray], lemma: str) -> np.ndarray | None:
    if lemma in vectors:
        return vectors[lemma]
    if "ё" in lemma:
        alt = lemma.replace("ё", "е")
        if alt in vectors:
            return vectors[alt]
    return None


def stratified_split(n: int, freqs: np.ndarray, seed: int = SEED, test_ratio: float = 0.2) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    order = np.argsort(-freqs, kind="mergesort")
    ranks = np.empty(n, dtype=np.int32)
    ranks[order] = np.arange(n)
    decile = np.minimum(9, (ranks * 10) // max(n, 1))
    train_idx = []
    test_idx = []
    for d in range(10):
        members = np.flatnonzero(decile == d)
        rng.shuffle(members)
        n_test = int(round(len(members) * test_ratio))
        if len(members) >= 5:
            n_test = min(max(n_test, 1), len(members) - 1)
        test_idx.append(members[:n_test])
        train_idx.append(members[n_test:])
    train = np.concatenate(train_idx)
    test = np.concatenate(test_idx)
    rng.shuffle(train)
    rng.shuffle(test)
    return train.astype(np.int32), test.astype(np.int32)


def split_validation(train_ids: np.ndarray, freqs: np.ndarray, seed: int = VAL_SEED, ratio: float = VAL_RATIO) -> tuple[np.ndarray, np.ndarray]:
    """Выделить validation из train. Индексы возвращаются в глобальной нумерации."""
    rng = np.random.default_rng(seed)
    local_freqs = freqs[train_ids]
    order = np.argsort(-local_freqs, kind="mergesort")
    ranks = np.empty(len(train_ids), dtype=np.int32)
    ranks[order] = np.arange(len(train_ids))
    decile = np.minimum(9, (ranks * 10) // max(len(train_ids), 1))
    fit_parts = []
    val_parts = []
    for d in range(10):
        members = np.flatnonzero(decile == d)
        rng.shuffle(members)
        n_val = int(round(len(members) * ratio))
        if len(members) >= 5:
            n_val = min(max(n_val, 1), len(members) - 1)
        val_parts.append(members[:n_val])
        fit_parts.append(members[n_val:])
    fit_local = np.concatenate(fit_parts)
    val_local = np.concatenate(val_parts)
    rng.shuffle(fit_local)
    rng.shuffle(val_local)
    return train_ids[fit_local].astype(np.int32), train_ids[val_local].astype(np.int32)


POS_MAP = {
    "s": "NOUN",
    "a": "ADJ",
    "v": "VERB",
    "adv": "ADV",
    "num": "NUM",
    "apro": "ADJ",
    "spro": "NOUN",
    "advpro": "ADV",
    "praedic": "ADV",
    "pr": "ADP",
    "conj": "CONJ",
    "part": "PART",
    "intj": "INTJ",
}


def load_word2vec(words: list[dict]) -> dict:
    model_path = RAW / "ruscorpora_upos_cbow_300_20_2019.model"
    vec_path = RAW / "ruscorpora_upos_cbow_300_20_2019.model.vectors.npy"
    if not model_path.exists() or not vec_path.exists():
        return {"available": False, "reason": "файлы Word2Vec не найдены"}
    try:
        from gensim.models import KeyedVectors
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": f"gensim недоступен: {exc}"}
    kv = KeyedVectors.load(str(model_path), mmap="r")
    by_lemma: dict[str, list[tuple[str, int]]] = {}
    for key, index in kv.key_to_index.items():
        lemma, _, tag = key.partition("_")
        lemma = lemma.lower().replace("ё", "е")
        by_lemma.setdefault(lemma, []).append((tag, int(index)))
    dim = int(kv.vectors.shape[1])
    out = np.zeros((len(words), dim), dtype=np.float32)
    found = np.zeros(len(words), dtype=bool)
    for i, row in enumerate(words):
        lemma = row["lemma"].replace("ё", "е")
        cands = by_lemma.get(lemma) or by_lemma.get(row["lemma"])
        if not cands:
            continue
        wanted = None
        for pos in row.get("pos") or []:
            tag = POS_MAP.get(pos)
            if tag:
                wanted = tag
                break
        chosen = cands[0][1]
        if wanted:
            for tag, index in cands:
                if tag == wanted:
                    chosen = index
                    break
        out[i] = np.asarray(kv.vectors[chosen], dtype=np.float32)
        found[i] = True
    np.save(CACHE / "word2vec.npy", out)
    np.save(CACHE / "word2vec_found.npy", found)
    return {
        "available": True,
        "model": "ruscorpora_upos_cbow_300_20_2019",
        "algorithm": "Word2Vec CBOW, без символьных n-грамм",
        "dim": dim,
        "matched": int(found.sum()),
        "missing": int((~found).sum()),
        "source": "RusVectores, Национальный корпус русского языка",
    }


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    rows, filter_stats = load_frequency_dictionary()
    print("frequency dictionary kept", filter_stats, flush=True)

    needed = {r["lemma"] for r in rows}
    needed |= {r["lemma"].replace("ё", "е") for r in rows}
    print("loading vectors for", len(needed), "candidates", flush=True)
    vectors, vec_stats = load_vectors(needed)
    print("vectors", vec_stats, flush=True)

    matched = []
    missing = 0
    for row in rows:
        vec = lookup(vectors, row["lemma"])
        if vec is None:
            missing += 1
            continue
        matched.append((row, vec))
    print("matched primary", len(matched), "missing", missing, flush=True)

    matched = matched[:TARGET]
    words = [row for row, _ in matched]
    emb = np.stack([vec for _, vec in matched]).astype(np.float32)
    freqs = np.array([row["freq"] for row in words], dtype=np.float64)
    train_idx, test_idx = stratified_split(len(words), freqs)
    fit_idx, val_idx = split_validation(train_idx, freqs)

    np.save(CACHE / "embeddings.npy", emb)
    np.save(CACHE / "train_idx.npy", train_idx)
    np.save(CACHE / "test_idx.npy", test_idx)
    np.save(CACHE / "fit_idx.npy", fit_idx)
    np.save(CACHE / "val_idx.npy", val_idx)
    (CACHE / "words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")

    pilot_n = min(5000, len(words))
    pilot_order = np.argsort(-freqs, kind="mergesort")[:pilot_n]
    pilot_freqs = freqs[pilot_order]
    p_train, p_test = stratified_split(pilot_n, pilot_freqs, seed=SEED)
    p_train_global = pilot_order[p_train]
    p_test_global = pilot_order[p_test]
    p_fit, p_val = split_validation(p_train_global, freqs)
    np.save(CACHE / "pilot_order.npy", pilot_order.astype(np.int32))
    np.save(CACHE / "pilot_train_idx.npy", p_train)
    np.save(CACHE / "pilot_test_idx.npy", p_test)
    np.save(CACHE / "pilot_fit_idx.npy", p_fit)
    np.save(CACHE / "pilot_val_idx.npy", p_val)
    np.save(CACHE / "pilot_test_global.npy", p_test_global.astype(np.int32))

    w2v_stats = load_word2vec(words)
    print("word2vec", w2v_stats, flush=True)

    meta = {
        "n": len(words),
        "target": TARGET,
        "dim": 300,
        "train": int(len(train_idx)),
        "test": int(len(test_idx)),
        "fit": int(len(fit_idx)),
        "validation": int(len(val_idx)),
        "pilot_n": int(pilot_n),
        "pilot_train": int(len(p_train)),
        "pilot_test": int(len(p_test)),
        "pilot_fit": int(len(p_fit)),
        "pilot_validation": int(len(p_val)),
        "filter": filter_stats,
        "missing_vectors": missing,
        "vectors": vec_stats,
        "expected_minilex1": {"n": 47087, "train": 37667, "test": 9420},
        "matches_minilex1_counts": len(words) == 47087 and len(train_idx) == 37667 and len(test_idx) == 9420,
        "split": "то же 80/20, что в minilex-1: стратификация по частотным децилям, seed 42",
        "validation_split": "15% train, стратификация по частотным децилям внутри train, seed 43",
        "embeddings": "fastText cc.ru.300, Common Crawl + Wikipedia, предобученные векторы",
        "word2vec": w2v_stats,
        "train_only": "Среднее, ковариация, whitening и обучаемые словари подгоняются только на fit.",
    }
    (CACHE / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
