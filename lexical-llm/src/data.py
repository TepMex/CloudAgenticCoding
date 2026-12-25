from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from src.paths import DATA, DATASETS, KEYS


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def load_split(split: str, *, with_keys: bool = False) -> list[dict[str, Any]]:
    if split == "paragraphs":
        rows = load_split("dev") + load_split("test")
        items = [row for row in rows if row.get("kind") == "paragraph"]
        if with_keys:
            keys = {**key_index("dev"), **key_index("test")}
            return [{**row, **keys[row["id"]]} for row in items]
        return items
    path = DATASETS / f"{split}.jsonl"
    if not path.exists():
        raise FileNotFoundError(path)
    rows = read_jsonl(path)
    # Generation must never see facts.
    clean = []
    for row in rows:
        item = {k: v for k, v in row.items() if k != "facts"}
        clean.append(item)
    if with_keys:
        keys = key_index(split if split != "smoke" else "smoke")
        merged = []
        for row in clean:
            extra = keys.get(row["id"], {})
            merged.append({**row, **extra})
        return merged
    return clean


def key_index(split: str) -> dict[str, dict[str, Any]]:
    path = KEYS / f"{split}.jsonl"
    return {row["id"]: row for row in read_jsonl(path)}


def dataset_fingerprint() -> str:
    h = hashlib.sha256()
    for path in sorted(DATA.rglob("*")):
        if path.is_file():
            h.update(path.relative_to(DATA).as_posix().encode())
            h.update(path.read_bytes())
    return h.hexdigest()


def verify_dataset() -> str:
    verify = DATA / "verify.py"
    if not verify.exists():
        raise FileNotFoundError("data/verify.py is missing")
    import runpy

    runpy.run_path(str(verify), run_name="__main__")
    return dataset_fingerprint()
