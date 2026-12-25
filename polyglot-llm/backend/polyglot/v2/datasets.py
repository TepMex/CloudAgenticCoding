from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from polyglot.paths import DATASETS_V2_NATURAL, DATASETS_V2_SYNTHETIC, ensure_dirs
from polyglot.v2.provenance import sha256_file, sha256_json


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def synthetic_manifest() -> dict[str, Any]:
    path = DATASETS_V2_SYNTHETIC / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_synthetic(name: str) -> list[dict[str, Any]]:
    path = DATASETS_V2_SYNTHETIC / name
    if not path.exists():
        raise FileNotFoundError(path)
    return read_jsonl(path)


def split_rows(rows: list[dict[str, Any]], split: str | None) -> list[dict[str, Any]]:
    if not split or split in {"all", "full"}:
        return list(rows)
    return [row for row in rows if row.get("split") == split]


def unique_by(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    seen = set()
    out = []
    for row in rows:
        value = row.get(key)
        if value in seen:
            continue
        seen.add(value)
        out.append(row)
    return out


def take_groups(rows: list[dict[str, Any]], n_groups: int, *, seed: int = 42, prefer_split: str | None = "holdout") -> list[dict[str, Any]]:
    pool = split_rows(rows, prefer_split) if prefer_split else list(rows)
    if not pool:
        pool = list(rows)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in pool:
        groups[str(row.get("group_id") or row.get("semantic_id") or row.get("sample_id"))].append(row)
    keys = list(groups)
    rng = random.Random(seed)
    rng.shuffle(keys)
    out: list[dict[str, Any]] = []
    for key in keys[: max(1, n_groups)]:
        out.extend(groups[key])
    return out


def take_suite(rows: list[dict[str, Any]], n: int, *, seed: int = 42, prefer_split: str | None = "holdout") -> list[dict[str, Any]]:
    pool = split_rows(rows, prefer_split) if prefer_split else list(rows)
    if len(pool) < n:
        extra = [row for row in rows if row not in pool]
        pool = pool + extra
    rng = random.Random(seed)
    # Keep group integrity: sample groups, then take items.
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in pool:
        groups[str(row.get("group_id") or row.get("semantic_id") or row.get("sample_id"))].append(row)
    keys = list(groups)
    rng.shuffle(keys)
    out: list[dict[str, Any]] = []
    for key in keys:
        out.extend(groups[key])
        if len({r.get("semantic_id") or r.get("sample_id") for r in out}) >= n:
            break
    # Trim to n unique semantic ids while keeping order.
    seen = set()
    trimmed = []
    for row in out:
        sid = row.get("semantic_id") or row.get("sample_id")
        if sid in seen:
            trimmed.append(row)
            continue
        if len(seen) >= n:
            break
        seen.add(sid)
        trimmed.append(row)
    return trimmed


def dataset_hash_for(paths: list[Path]) -> str:
    payload = {str(path.name): sha256_file(path) for path in paths if path.exists()}
    return sha256_json(payload)


def prepare_natural_corpora(*, max_xnli: int = 1200, max_wiki: int = 40, max_opus: int = 800) -> dict[str, Any]:
    """Download open natural corpora. Does not overwrite synthetic files."""
    ensure_dirs()
    report: dict[str, Any] = {"sources": {}, "errors": []}
    try:
        from datasets import load_dataset

        xnli_rows = []
        seen = set()
        for split_name, split in (("validation", "validation"), ("test", "test")):
            ds = load_dataset("facebook/xnli", "all_languages", split=split)
            for i, row in enumerate(ds):
                premise = row["premise"]
                en = premise["en"]
                if en in seen:
                    continue
                seen.add(en)
                xnli_rows.append(
                    {
                        "sample_id": f"xnli-{split_name}-{i:04d}",
                        "semantic_id": f"xnli-{split_name}-{len(xnli_rows):04d}",
                        "group_id": f"xnli-{split_name}-{len(xnli_rows):04d}",
                        "concept_id": None,
                        "template_id": "xnli_premise",
                        "language": "multi",
                        "source": "facebook/xnli",
                        "split": "validation" if split_name == "validation" else "holdout",
                        "text": {"ru": premise["ru"], "zh": premise["zh"], "en": premise["en"]},
                    }
                )
                if len(xnli_rows) >= max_xnli:
                    break
            if len(xnli_rows) >= max_xnli:
                break
        write_jsonl(DATASETS_V2_NATURAL / "xnli_parallel.jsonl", xnli_rows)
        report["sources"]["xnli_parallel"] = {"n": len(xnli_rows), "license": "XNLI, research use; original MNLI premises"}
    except Exception as exc:
        report["errors"].append(f"xnli: {exc}")

    try:
        from datasets import load_dataset

        opus_ru = load_dataset("Helsinki-NLP/opus-100", "en-ru", split="test")
        opus_zh = load_dataset("Helsinki-NLP/opus-100", "en-zh", split="test")
        ru_rows = []
        for i, row in enumerate(opus_ru):
            tr = row["translation"]
            ru_rows.append(
                {
                    "sample_id": f"opus-en-ru-{i:04d}",
                    "semantic_id": f"opus-en-ru-{i:04d}",
                    "group_id": f"opus-en-ru-{i:04d}",
                    "template_id": "opus100",
                    "language": "multi",
                    "source": "Helsinki-NLP/opus-100/en-ru",
                    "split": "holdout",
                    "text": {"en": tr["en"], "ru": tr["ru"]},
                }
            )
            if len(ru_rows) >= max_opus:
                break
        zh_rows = []
        for i, row in enumerate(opus_zh):
            tr = row["translation"]
            zh_rows.append(
                {
                    "sample_id": f"opus-en-zh-{i:04d}",
                    "semantic_id": f"opus-en-zh-{i:04d}",
                    "group_id": f"opus-en-zh-{i:04d}",
                    "template_id": "opus100",
                    "language": "multi",
                    "source": "Helsinki-NLP/opus-100/en-zh",
                    "split": "holdout",
                    "text": {"en": tr["en"], "zh": tr["zh"]},
                }
            )
            if len(zh_rows) >= max_opus:
                break
        write_jsonl(DATASETS_V2_NATURAL / "opus_en_ru.jsonl", ru_rows)
        write_jsonl(DATASETS_V2_NATURAL / "opus_en_zh.jsonl", zh_rows)
        report["sources"]["opus_en_ru"] = {"n": len(ru_rows)}
        report["sources"]["opus_en_zh"] = {"n": len(zh_rows)}
    except Exception as exc:
        report["errors"].append(f"opus: {exc}")

    try:
        from datasets import load_dataset

        wiki = load_dataset("wikimedia/wikipedia", "20231101.zh", split="train", streaming=True)
        wiki_rows = []
        for i, row in enumerate(wiki):
            text = (row.get("text") or "").strip()
            if len(text) < 80:
                continue
            snippet = text[:600]
            wiki_rows.append(
                {
                    "sample_id": f"wiki-zh-{i:04d}",
                    "semantic_id": f"wiki-zh-{row.get('id', i)}",
                    "group_id": f"wiki-zh-{row.get('id', i)}",
                    "template_id": "wikipedia_lead",
                    "language": "zh",
                    "source": "wikimedia/wikipedia/20231101.zh",
                    "split": "holdout",
                    "level": "unrated_wikipedia",
                    "title": row.get("title"),
                    "text": snippet,
                    "qa": [],
                }
            )
            if len(wiki_rows) >= max_wiki:
                break
        write_jsonl(DATASETS_V2_NATURAL / "wiki_zh.jsonl", wiki_rows)
        report["sources"]["wiki_zh"] = {"n": len(wiki_rows), "license": "CC BY-SA Wikipedia extracts"}
    except Exception as exc:
        report["errors"].append(f"wiki_zh: {exc}")

    # Pairwise natural files are not triple-parallel; record that explicitly.
    report["flores200"] = "unavailable_gated_in_this_environment"
    manifest_path = DATASETS_V2_NATURAL / "manifest.json"
    files = list(DATASETS_V2_NATURAL.glob("*.jsonl"))
    report["hashes"] = {path.name: sha256_file(path) for path in files}
    manifest_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def load_natural(name: str) -> list[dict[str, Any]]:
    path = DATASETS_V2_NATURAL / name
    if not path.exists():
        return []
    return read_jsonl(path)


def e11_hard_negatives(row: dict[str, Any], pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Same group, one of reverse/negative/verb changed."""
    gid = row.get("group_id")
    out = []
    for other in pool:
        if other.get("sample_id") == row.get("sample_id"):
            continue
        if other.get("group_id") != gid:
            continue
        diffs = 0
        for key in ("reverse", "negative", "verb"):
            if other.get(key) != row.get(key):
                diffs += 1
        if diffs == 1:
            out.append(other)
    return out
