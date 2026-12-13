"""Построение базисов. Все обучаемые шаги используют только train."""

from __future__ import annotations

import numpy as np
from sklearn.cluster import MiniBatchKMeans
from sklearn.decomposition import FastICA, MiniBatchDictionaryLearning, PCA

from experiment.textutil import dominant_stem_share


def _normalize_rows(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.maximum(n, 1e-12)


def unique_nearest(centers: np.ndarray, train_x: np.ndarray, train_ids: np.ndarray) -> np.ndarray:
    """Назначить каждому центру ближайшее ещё не занятое слово train по косинусу."""
    c = _normalize_rows(centers.astype(np.float32))
    t = _normalize_rows(train_x.astype(np.float32))
    sims = c @ t.T
    chosen = []
    used = set()
    # greedy by best available similarity
    order = np.argsort(-sims.max(axis=1))
    assigned = {}
    for ci in order:
        ranked = np.argsort(-sims[ci])
        pick = None
        for j in ranked:
            if int(j) not in used:
                pick = int(j)
                break
        if pick is None:
            break
        used.add(pick)
        assigned[int(ci)] = pick
    for ci in range(len(centers)):
        if ci in assigned:
            chosen.append(int(train_ids[assigned[ci]]))
    return np.array(chosen, dtype=np.int32)


def frequency_basis(train_ids: np.ndarray, freqs: np.ndarray, size: int) -> np.ndarray:
    order = train_ids[np.argsort(-freqs[train_ids], kind="mergesort")]
    return order[:size].astype(np.int32)


def random_basis(train_ids: np.ndarray, size: int, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    pick = rng.choice(train_ids, size=min(size, len(train_ids)), replace=False)
    return pick.astype(np.int32)


def kmeans_basis(train_x: np.ndarray, train_ids: np.ndarray, size: int, seed: int = 42) -> np.ndarray:
    k = min(size, len(train_ids))
    model = MiniBatchKMeans(
        n_clusters=k,
        random_state=seed,
        batch_size=1024,
        n_init=3,
        max_iter=80,
    )
    model.fit(train_x)
    return unique_nearest(model.cluster_centers_, train_x, train_ids)[:size]


def dictlearn_basis(train_x: np.ndarray, train_ids: np.ndarray, size: int, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = len(train_x)
    take = min(n, 6000)
    sub = rng.choice(n, size=take, replace=False)
    k = min(size, take - 1)
    model = MiniBatchDictionaryLearning(
        n_components=k,
        random_state=seed,
        max_iter=25,
        batch_size=256,
        transform_algorithm="lasso_cd",
    )
    model.fit(train_x[sub])
    atoms = model.components_.astype(np.float32)
    return unique_nearest(atoms, train_x, train_ids)[:size]


def archetypal_basis(train_x: np.ndarray, train_ids: np.ndarray, size: int, seed: int = 42) -> np.ndarray:
    """Приближённый archetypal analysis: крайние точки выпуклой оболочки train."""
    rng = np.random.default_rng(seed)
    n = len(train_x)
    take = min(n, 2500)
    sub_local = rng.choice(n, size=take, replace=False)
    x = train_x[sub_local]
    # reduce dimension using PCA fitted on this train subsample only
    dim = min(32, x.shape[1], take - 1)
    pca = PCA(n_components=dim, random_state=seed)
    z = pca.fit_transform(x)
    k = min(size, take)
    chosen_local = _furthest_sum(z, k, rng)
    # hull-seeking refinement
    for _ in range(3):
        centers = z[chosen_local]
        # nearest archetype
        d2 = ((z[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        owner = np.argmin(d2, axis=1)
        centroid = z.mean(axis=0)
        updated = []
        used = set()
        for a in range(k):
            members = np.flatnonzero(owner == a)
            if len(members) == 0:
                updated.append(int(chosen_local[a]))
                used.add(int(chosen_local[a]))
                continue
            dist = ((z[members] - centroid) ** 2).sum(axis=1)
            ranked = members[np.argsort(-dist)]
            pick = int(ranked[0])
            for cand in ranked:
                if int(cand) not in used:
                    pick = int(cand)
                    break
            used.add(pick)
            updated.append(pick)
        chosen_local = np.array(updated, dtype=np.int32)
    global_ids = train_ids[sub_local[chosen_local]]
    # if refinement collapsed duplicates, fill from remaining furthest points
    if len(set(global_ids.tolist())) < len(global_ids):
        global_ids = np.array(list(dict.fromkeys(global_ids.tolist())), dtype=np.int32)
    if len(global_ids) < size:
        extra = _furthest_sum(z, min(take, size * 2), rng)
        for loc in extra:
            gid = int(train_ids[sub_local[int(loc)]])
            if gid not in set(global_ids.tolist()):
                global_ids = np.append(global_ids, gid)
            if len(global_ids) >= size:
                break
    return global_ids[:size].astype(np.int32)


def _furthest_sum(z: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    n = len(z)
    start = int(rng.integers(0, n))
    chosen = [start]
    dist = ((z - z[start]) ** 2).sum(axis=1)
    for _ in range(1, k):
        nxt = int(np.argmax(dist))
        chosen.append(nxt)
        dist = dist + ((z - z[nxt]) ** 2).sum(axis=1)
        dist[chosen] = -1
    return np.array(chosen, dtype=np.int32)


def fit_axes(train_x: np.ndarray, n_axes: int = 128, seed: int = 42) -> dict:
    n_axes = min(n_axes, train_x.shape[1], len(train_x) - 1)
    mean = train_x.mean(axis=0)
    centered = train_x - mean
    pca = PCA(n_components=n_axes, random_state=seed, svd_solver="randomized")
    pca.fit(centered)
    ica = FastICA(
        n_components=n_axes,
        random_state=seed,
        whiten="unit-variance",
        max_iter=400,
        tol=1e-3,
    )
    ica_ok = True
    ica_error = ""
    try:
        ica.fit(centered)
        ica_components = ica.components_.astype(np.float32)
    except Exception as exc:  # noqa: BLE001
        ica_ok = False
        ica_error = str(exc)
        ica_components = pca.components_.astype(np.float32)
    return {
        "mean": mean.astype(np.float32),
        "pca_components": pca.components_.astype(np.float32),
        "pca_variance": pca.explained_variance_ratio_.astype(np.float32),
        "ica_components": ica_components,
        "ica_ok": ica_ok,
        "ica_error": ica_error,
        "n_axes": n_axes,
    }


def project(x: np.ndarray, mean: np.ndarray, components: np.ndarray) -> np.ndarray:
    return (x - mean) @ components.T


def describe_axes(
    scores_train: np.ndarray,
    train_ids: np.ndarray,
    words: list[str],
    pos_lists: list[list[str]],
    freqs: np.ndarray,
    variance: np.ndarray | None = None,
    top: int = 8,
) -> list[dict]:
    axes = []
    n_axes = scores_train.shape[1]
    for a in range(n_axes):
        col = scores_train[:, a]
        order = np.argsort(col)
        neg_local = order[:top]
        pos_local = order[::-1][:top]
        median = float(np.median(col))
        mid_local = np.argsort(np.abs(col - median))[:top]
        pole_words = [words[int(train_ids[i])] for i in list(pos_local) + list(neg_local)]
        pos_counter: dict[str, int] = {}
        for i in list(pos_local) + list(neg_local):
            tags = pos_lists[int(train_ids[i])] or ["?"]
            tag = tags[0]
            pos_counter[tag] = pos_counter.get(tag, 0) + 1
        pos_purity = max(pos_counter.values()) / max(len(pole_words), 1)
        # excess kurtosis of projections: geometric shape, not interpretability
        centered = col - col.mean()
        std = float(centered.std()) + 1e-12
        kurt = float(np.mean((centered / std) ** 4) - 3.0)
        pole_freq_rank = float(np.median(freqs[train_ids[np.concatenate([pos_local, neg_local])]]))
        axes.append(
            {
                "axis": a,
                "positive": [words[int(train_ids[i])] for i in pos_local],
                "negative": [words[int(train_ids[i])] for i in neg_local],
                "middle": [words[int(train_ids[i])] for i in mid_local],
                "stem_share": round(dominant_stem_share(pole_words), 4),
                "pos_purity": round(float(pos_purity), 4),
                "kurtosis": round(kurt, 4),
                "variance": None if variance is None else round(float(variance[a]), 6),
                "pole_median_freq": round(pole_freq_rank, 4),
                "score_min": round(float(col.min()), 4),
                "score_max": round(float(col.max()), 4),
                "score_median": round(median, 4),
                "hist": _hist(col),
            }
        )
    return axes


def _hist(col: np.ndarray, bins: int = 16) -> list[int]:
    counts, _ = np.histogram(col, bins=bins)
    return [int(v) for v in counts]


def axis_basis(
    scores_train: np.ndarray,
    train_ids: np.ndarray,
    freqs: np.ndarray,
    size: int,
    axis_order: np.ndarray | None = None,
) -> np.ndarray:
    """Слова полюсов и середин. При нехватке добавляются следующие по крайности слова."""
    n_axes = scores_train.shape[1]
    if axis_order is None:
        axis_order = np.arange(n_axes)
    selected: list[int] = []
    used: set[int] = set()

    def take(local_index: int) -> None:
        gid = int(train_ids[local_index])
        if gid not in used:
            used.add(gid)
            selected.append(gid)

    # depth grows until the requested size is filled
    max_depth = 12
    for depth in range(max_depth):
        for axis in axis_order:
            col = scores_train[:, int(axis)]
            order = np.argsort(col)
            # positive pole candidates from the extreme end inward
            pos_cand = order[::-1]
            neg_cand = order
            median = float(np.median(col))
            mid_cand = np.argsort(np.abs(col - median))
            # prefer more frequent word among near-median ties only for the first middle slot
            if depth < len(pos_cand):
                take(int(pos_cand[depth]))
            if len(selected) >= size:
                return np.array(selected[:size], dtype=np.int32)
            if depth < len(neg_cand):
                take(int(neg_cand[depth]))
            if len(selected) >= size:
                return np.array(selected[:size], dtype=np.int32)
            # middle words enter from the first depth, so size 384 can include middles
            # For sizes up to 256, poles fill first; middles are appended after both poles
            # of the current depth only when size asks for more than two words per axis.
        if len(selected) >= size:
            return np.array(selected[:size], dtype=np.int32)
        # after poles of this depth, add middle words if the dictionary still needs them
        # and the requested size is large enough that poles alone are not the target.
        # Always add middles after poles so larger dictionaries include central words.
        for axis in axis_order:
            col = scores_train[:, int(axis)]
            median = float(np.median(col))
            mid_cand = np.argsort(np.abs(col - median))
            if depth < len(mid_cand):
                take(int(mid_cand[depth]))
            if len(selected) >= size:
                return np.array(selected[:size], dtype=np.int32)
    # fallback: most frequent remaining train words
    if len(selected) < size:
        for gid in train_ids[np.argsort(-freqs[train_ids], kind="mergesort")]:
            gid = int(gid)
            if gid not in used:
                selected.append(gid)
                used.add(gid)
            if len(selected) >= size:
                break
    return np.array(selected[:size], dtype=np.int32)
