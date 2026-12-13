"""Сбор частотных лемм, фильтрация и сопоставление с векторами fastText."""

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


def load_frequency_dictionary() -> list[dict]:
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


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    rows, filter_stats = load_frequency_dictionary()
    print("frequency dictionary kept", filter_stats, flush=True)

    needed = {r["lemma"] for r in rows}
    # include ё/е variants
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

    # Do not pad the list with subtitle forms: they reintroduce names and non-lemmas.
    # The requested 50000 are taken from the frequency dictionary; names, garbage,
    # and lemmas without a pretrained vector are then excluded.
    extra_stats = {
        "added": 0,
        "candidates": 0,
        "reason": "supplement disabled to keep proper names and non-lemmas out",
    }
    matched = matched[:TARGET]
    words = [row for row, _ in matched]
    emb = np.stack([vec for _, vec in matched]).astype(np.float32)
    freqs = np.array([row["freq"] for row in words], dtype=np.float64)
    train_idx, test_idx = stratified_split(len(words), freqs)

    np.save(CACHE / "embeddings.npy", emb)
    np.save(CACHE / "train_idx.npy", train_idx)
    np.save(CACHE / "test_idx.npy", test_idx)
    (CACHE / "words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")

    # pilot uses the 5000 most frequent prepared lemmas, with its own split
    pilot_n = min(5000, len(words))
    pilot_order = np.argsort(-freqs, kind="mergesort")[:pilot_n]
    pilot_freqs = freqs[pilot_order]
    p_train, p_test = stratified_split(pilot_n, pilot_freqs, seed=SEED)
    np.save(CACHE / "pilot_order.npy", pilot_order.astype(np.int32))
    np.save(CACHE / "pilot_train_idx.npy", p_train)
    np.save(CACHE / "pilot_test_idx.npy", p_test)

    meta = {
        "n": len(words),
        "target": TARGET,
        "dim": 300,
        "train": int(len(train_idx)),
        "test": int(len(test_idx)),
        "pilot_n": int(pilot_n),
        "pilot_train": int(len(p_train)),
        "pilot_test": int(len(p_test)),
        "filter": filter_stats,
        "missing_vectors": missing,
        "vectors": vec_stats,
        "supplement": extra_stats,
        "sources": {
            "freq2011": sum(1 for w in words if w["source"] == "freq2011"),
            "opensubtitles": sum(1 for w in words if w["source"] == "opensubtitles"),
        },
        "frequency_note": "Исходный список — частотный словарь лемм 2011 года. После исключения имён собственных, мусора и лемм без вектора fastText остаётся очищенная частотная лексика. Список не дополняется формами из субтитров, потому что такое дополнение возвращает имена и не-леммы.",
        "split": "80/20, стратификация по частотным децилям, seed 42",
        "embeddings": "fastText cc.ru.300, Common Crawl + Wikipedia, предобученные векторы",
    }
    (CACHE / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
