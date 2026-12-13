"""Интерпретация признаков, классификация и устойчивость."""

from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment

from experiment.textutil import dominant_stem_share, is_cognate, normalize

SPATIAL_TIME = {
    "время", "день", "ночь", "утро", "вечер", "год", "час", "минута", "неделя", "месяц",
    "вчера", "сегодня", "завтра", "рано", "поздно", "место", "город", "дом", "улица",
    "север", "юг", "запад", "восток", "верх", "низ", "лево", "право", "внутри", "снаружи",
    "далеко", "близко", "здесь", "там", "куда", "где", "путь", "дорога", "край", "центр",
    "пространство", "расстояние", "высота", "глубина", "берег", "поле", "лес", "река",
}

EMOTION = {
    "радость", "горе", "страх", "гнев", "любовь", "ненависть", "печаль", "счастье",
    "ужас", "стыд", "вина", "обида", "злость", "тоска", "надежда", "тревога",
    "хороший", "плохой", "добрый", "злой", "милый", "ужасный", "прекрасный",
    "страшный", "веселый", "грустный", "счастливый", "несчастный", "добрый",
    "оценка", "лучше", "хуже", "важно", "нужно", "приятно", "больно",
}

CLASS_RU = {
    "category": "семантические категории",
    "property": "свойства объектов",
    "action": "действия",
    "space_time": "пространственные и временные отношения",
    "emotion": "эмоциональные и оценочные характеристики",
    "grammar": "грамматические признаки",
    "morphology": "морфологические и орфографические признаки",
    "mixed": "смешанные и неинтерпретируемые признаки",
}


def _pos_tag(pos_lists: list[list[str]], gid: int) -> str:
    tags = pos_lists[gid] or ["?"]
    return tags[0]


def char_ngrams(word: str, n: int = 3) -> set[str]:
    w = normalize(word)
    if len(w) < n:
        return {w}
    return {w[i : i + n] for i in range(len(w) - n + 1)}


def mean_char_jaccard(words: list[str]) -> float:
    if len(words) < 2:
        return 0.0
    grams = [char_ngrams(w) for w in words]
    scores = []
    for i in range(len(grams)):
        for j in range(i + 1, len(grams)):
            union = len(grams[i] | grams[j])
            if union == 0:
                continue
            scores.append(len(grams[i] & grams[j]) / union)
    return float(np.mean(scores)) if scores else 0.0


def share_prefix(words: list[str], n: int = 3) -> float:
    if not words:
        return 0.0
    counts: dict[str, int] = {}
    for w in words:
        key = normalize(w)[:n]
        counts[key] = counts.get(key, 0) + 1
    return max(counts.values()) / len(words)


def share_suffix(words: list[str], n: int = 3) -> float:
    if not words:
        return 0.0
    counts: dict[str, int] = {}
    for w in words:
        key = normalize(w)[-n:]
        counts[key] = counts.get(key, 0) + 1
    return max(counts.values()) / len(words)


def cognate_share(words: list[str]) -> float:
    if len(words) < 2:
        return 0.0
    hits = 0
    total = 0
    for i in range(len(words)):
        for j in range(i + 1, len(words)):
            total += 1
            if is_cognate(words[i], words[j]):
                hits += 1
    return hits / max(total, 1)


def independent_coherence(words: list[str], ids: list[int], other: np.ndarray | None, other_ok: np.ndarray | None) -> float | None:
    if other is None or other_ok is None or len(ids) < 2:
        return None
    vecs = []
    for gid in ids:
        if other_ok[gid]:
            vecs.append(other[gid])
    if len(vecs) < 2:
        return None
    mat = np.stack(vecs).astype(np.float32)
    mat = mat / np.maximum(np.linalg.norm(mat, axis=1, keepdims=True), 1e-12)
    sims = mat @ mat.T
    n = len(mat)
    return float((sims.sum() - n) / max(n * (n - 1), 1))


def classify_feature(info: dict) -> str:
    if info["dead"] or info["activation_freq"] < 0.001:
        return "mixed"
    if info["cognate_share"] >= 0.40 or info["suffix_share"] >= 0.55 or info["prefix_share"] >= 0.55:
        return "morphology"
    if info["char_jaccard"] >= 0.35 and info["cognate_share"] >= 0.25:
        return "morphology"
    if info["short_share"] >= 0.60:
        return "morphology"
    if info["pos_purity"] >= 0.85 and info["suffix_share"] >= 0.50:
        return "grammar"
    top = info["top30"]
    space_hits = sum(1 for w in top if normalize(w) in SPATIAL_TIME)
    emotion_hits = sum(1 for w in top if normalize(w) in EMOTION)
    if space_hits >= 3:
        return "space_time"
    if emotion_hits >= 3:
        return "emotion"
    major = info["pos_major"]
    if major.startswith("v") and info["pos_purity"] >= 0.50:
        return "action"
    if major.startswith("a") and info["pos_purity"] >= 0.50:
        return "property"
    if major.startswith("s") and info["pos_purity"] >= 0.45:
        return "category"
    if info["pos_purity"] >= 0.85:
        return "grammar"
    return "mixed"


def heuristic_name(info: dict) -> str:
    words = info["characteristic"][:3] or info["top30"][:3]
    if not words:
        return f"признак {info['index']}"
    return " / ".join(words[:2])


def describe_features(
    activations: np.ndarray,
    decoder: np.ndarray,
    source_ids: np.ndarray,
    words: list[str],
    pos_lists: list[list[str]],
    emb: np.ndarray,
    other: np.ndarray | None = None,
    other_ok: np.ndarray | None = None,
    max_features: int | None = None,
) -> list[dict]:
    """activations: rows correspond to source_ids."""
    n_features = activations.shape[1]
    freq = np.mean(np.abs(activations) > 1e-6, axis=0)
    limit = n_features if max_features is None else min(n_features, max_features)
    # describe the most used features first, but keep original indices
    order = np.argsort(-freq)
    chosen = order[:limit]
    fit_emb = emb[source_ids]
    fit_norm = fit_emb / np.maximum(np.linalg.norm(fit_emb, axis=1, keepdims=True), 1e-12)
    dec_norm = decoder / np.maximum(np.linalg.norm(decoder, axis=1, keepdims=True), 1e-12)
    features = []
    n_rows = len(source_ids)
    for fi in chosen:
        col = activations[:, fi]
        top_local = np.argsort(-col)[:30]
        top_ids = [int(source_ids[i]) for i in top_local if col[i] > 0]
        top_words = [words[i] for i in top_ids]
        df = float(np.sum(col > 1e-6))
        spec = col * np.log((n_rows + 1.0) / (df + 1.0))
        spec_local = np.argsort(-spec)[:10]
        characteristic = [words[int(source_ids[i])] for i in spec_local if col[i] > 0]
        sims = dec_norm[fi] @ fit_norm.T
        near_local = np.argsort(-sims)[:8]
        nearest = [
            {"word": words[int(source_ids[i])], "cosine": round(float(sims[i]), 4)}
            for i in near_local
        ]
        pos_counter: dict[str, int] = {}
        for gid in top_ids:
            tag = _pos_tag(pos_lists, gid)
            pos_counter[tag] = pos_counter.get(tag, 0) + 1
        pos_major = max(pos_counter, key=pos_counter.get) if pos_counter else "?"
        pos_purity = (pos_counter.get(pos_major, 0) / max(len(top_ids), 1)) if top_ids else 0.0
        hist_counts, hist_edges = np.histogram(col, bins=12)
        info = {
            "index": int(fi),
            "top30": top_words,
            "characteristic": characteristic,
            "nearest": nearest,
            "activation_freq": round(float(freq[fi]), 5),
            "activation_mean": round(float(np.mean(col)), 5),
            "activation_max": round(float(np.max(col)), 5),
            "dead": bool(freq[fi] < 0.001),
            "hist": [int(v) for v in hist_counts],
            "hist_edges": [round(float(v), 4) for v in hist_edges],
            "pos": pos_counter,
            "pos_major": pos_major,
            "pos_purity": round(float(pos_purity), 4),
            "prefix_share": round(share_prefix(top_words), 4),
            "suffix_share": round(share_suffix(top_words), 4),
            "cognate_share": round(cognate_share(top_words), 4),
            "stem_share": round(dominant_stem_share(top_words), 4) if top_words else 0.0,
            "char_jaccard": round(mean_char_jaccard(top_words), 4),
            "short_share": round(float(np.mean([len(normalize(w)) <= 3 for w in top_words])) if top_words else 0.0, 4),
            "independent_coherence": None,
        }
        coh = independent_coherence(top_words, top_ids, other, other_ok)
        if coh is not None:
            info["independent_coherence"] = round(coh, 4)
        info["class_id"] = classify_feature(info)
        info["class"] = CLASS_RU[info["class_id"]]
        info["name"] = heuristic_name(info)
        info["name_source"] = "heuristic"
        features.append(info)
    features.sort(key=lambda item: item["index"])
    return features


def match_features(decoder_a: np.ndarray, decoder_b: np.ndarray, acts_a: np.ndarray, acts_b: np.ndarray, words_a: list[list[str]], words_b: list[list[str]]) -> dict:
    a = decoder_a / np.maximum(np.linalg.norm(decoder_a, axis=1, keepdims=True), 1e-12)
    b = decoder_b / np.maximum(np.linalg.norm(decoder_b, axis=1, keepdims=True), 1e-12)
    sim = a @ b.T
    # Hungarian maximises similarity
    row, col = linear_sum_assignment(-sim)
    matched = sim[row, col]
    jaccards = []
    for i, j in zip(row, col):
        sa = set(words_a[i][:10]) if i < len(words_a) else set()
        sb = set(words_b[j][:10]) if j < len(words_b) else set()
        union = len(sa | sb)
        jaccards.append(len(sa & sb) / union if union else 0.0)
    # activation correlation after matching, on shared rows
    corrs = []
    n = min(len(acts_a), len(acts_b), 1500)
    for i, j in zip(row, col):
        va = acts_a[:n, i]
        vb = acts_b[:n, j]
        if float(np.std(va)) < 1e-8 or float(np.std(vb)) < 1e-8:
            corrs.append(0.0)
            continue
        corrs.append(float(np.corrcoef(va, vb)[0, 1]))
    return {
        "n_matched": int(len(matched)),
        "decoder_cosine_mean": round(float(np.mean(matched)), 4),
        "decoder_cosine_median": round(float(np.median(matched)), 4),
        "share_cosine_ge_070": round(float(np.mean(matched >= 0.70)), 4),
        "top10_jaccard_mean": round(float(np.mean(jaccards)), 4),
        "activation_corr_mean": round(float(np.mean(corrs)), 4),
    }


def top_words_for_match(activations: np.ndarray, source_ids: np.ndarray, words: list[str], take: int = 10) -> list[list[str]]:
    out = []
    for fi in range(activations.shape[1]):
        local = np.argsort(-activations[:, fi])[:take]
        out.append([words[int(source_ids[i])] for i in local])
    return out


def embed_umap(decoder: np.ndarray, seed: int = 42) -> tuple[np.ndarray, str]:
    try:
        import umap

        n_neighbors = min(15, max(2, len(decoder) - 1))
        reducer = umap.UMAP(n_components=2, n_neighbors=n_neighbors, min_dist=0.15, random_state=seed, metric="cosine")
        coords = reducer.fit_transform(decoder)
        return np.asarray(coords, dtype=np.float32), "umap"
    except Exception:
        centered = decoder - decoder.mean(axis=0, keepdims=True)
        # deterministic PCA fallback, labelled as such
        _, _, vt = np.linalg.svd(centered, full_matrices=False)
        coords = centered @ vt[:2].T
        return coords.astype(np.float32), "pca_fallback"
