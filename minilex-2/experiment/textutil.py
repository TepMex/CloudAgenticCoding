"""Фильтры лемм, основы и проверка однокоренных слов.

Логика совпадает с minilex-1, чтобы подготовка данных осталась той же.
"""

from __future__ import annotations

import re

CYR = re.compile(r"^[а-яё]+(?:-[а-яё]+)*$")
REPEAT = re.compile(r"(.)\1\1")
SHORT_OK = {"а", "в", "и", "к", "о", "с", "у", "я", "б"}

PREFIXES = tuple(
    sorted(
        [
            "без",
            "бес",
            "взо",
            "вз",
            "вс",
            "воз",
            "вос",
            "вы",
            "до",
            "за",
            "изо",
            "из",
            "ис",
            "на",
            "над",
            "недо",
            "об",
            "обо",
            "от",
            "ото",
            "пере",
            "по",
            "под",
            "подо",
            "пре",
            "пред",
            "при",
            "про",
            "раз",
            "рас",
            "со",
        ],
        key=len,
        reverse=True,
    )
)

SUFFIXES = tuple(
    sorted(
        [
            "иями",
            "ями",
            "ами",
            "ого",
            "ему",
            "ыми",
            "ими",
            "ение",
            "ание",
            "ость",
            "тель",
            "ник",
            "ниц",
            "чик",
            "щик",
            "ывать",
            "ивать",
            "овать",
            "евать",
            "нуть",
            "ать",
            "ять",
            "еть",
            "ить",
            "ыть",
            "уть",
            "ный",
            "ной",
            "ний",
            "ский",
            "цкий",
            "овый",
            "евый",
            "ивый",
            "ый",
            "ий",
            "ой",
            "ая",
            "яя",
            "ое",
            "ее",
            "ые",
            "ов",
            "ев",
            "ка",
            "ок",
            "ек",
            "ик",
            "ец",
        ],
        key=len,
        reverse=True,
    )
)

DIMINUTIVE = ("ик", "чик", "ок", "ек", "ка", "очк", "ечк", "ушк", "юшк", "ищ", "оньк", "еньк", "ышк")


def normalize(word: str) -> str:
    return word.strip().lower().replace("ё", "е")


def is_garbage(lemma: str) -> bool:
    w = lemma.strip().lower()
    if not w or not CYR.match(w):
        return True
    if REPEAT.search(w):
        return True
    if len(w) > 32:
        return True
    if len(w) == 1 and w not in SHORT_OK:
        return True
    parts = w.split("-")
    if any(len(p) == 0 for p in parts):
        return True
    if len(parts) > 1 and all(len(p) <= 1 for p in parts):
        return True
    if len(set(w.replace("-", ""))) == 1 and len(w) > 2:
        return True
    return False


def stem(word: str) -> str:
    w = normalize(word).replace("-", "")
    for prefix in PREFIXES:
        min_rest = 5 if len(prefix) <= 2 else 4
        if w.startswith(prefix) and len(w) - len(prefix) >= min_rest:
            w = w[len(prefix) :]
            break
    for _ in range(3):
        cut = False
        for suffix in SUFFIXES:
            if w.endswith(suffix) and len(w) - len(suffix) >= 4:
                w = w[: -len(suffix)]
                cut = True
                break
        if not cut:
            break
    if len(w) >= 4 and w[-1] in "аеиоуыэюяьй":
        w = w[:-1]
    return w


def common_prefix_len(a: str, b: str) -> int:
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i


def is_cognate(a: str, b: str) -> bool:
    """Эвристика однокоренности. Ошибки возможны в обе стороны."""
    a_n = normalize(a).replace("-", "")
    b_n = normalize(b).replace("-", "")
    if not a_n or not b_n:
        return False
    if a_n == b_n:
        return True
    short, long_ = (a_n, b_n) if len(a_n) <= len(b_n) else (b_n, a_n)
    if len(short) >= 3 and long_.startswith(short):
        rest = long_[len(short) :]
        if any(rest == s or rest.startswith(s) for s in DIMINUTIVE):
            return True
    sa, sb = stem(a_n), stem(b_n)
    if sa == sb and len(sa) >= 3:
        return True
    pref = common_prefix_len(a_n, b_n)
    shorter_len = min(len(a_n), len(b_n))
    if pref >= 5 and pref >= shorter_len - 3 and pref / shorter_len >= 0.7:
        return True
    return False


def dominant_stem_share(words: list[str]) -> float:
    """Доля самой большой группы взаимно однокоренных слов."""
    n = len(words)
    if n == 0:
        return 0.0
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            if is_cognate(words[i], words[j]):
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri
    counts: dict[int, int] = {}
    for i in range(n):
        root = find(i)
        counts[root] = counts.get(root, 0) + 1
    return max(counts.values()) / n
