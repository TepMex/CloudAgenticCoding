from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from polyglot.v2 import PROTOCOL_VERSION


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(payload: Any) -> str:
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return sha256_bytes(blob)


def git_commit(root: Path) -> str | None:
    try:
        out = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, stderr=subprocess.DEVNULL)
        return out.decode("utf-8").strip()
    except Exception:
        return None


def library_versions() -> dict[str, str]:
    versions = {"python": sys.version.split()[0], "platform": platform.platform()}
    for name in ("torch", "transformers", "numpy", "scipy", "pandas", "tokenizers"):
        try:
            module = __import__(name)
            versions[name] = getattr(module, "__version__", "unknown")
        except Exception:
            versions[name] = "missing"
    return versions


def model_revision(model_id: str) -> str | None:
    try:
        from huggingface_hub import snapshot_download

        path = Path(snapshot_download(model_id, local_files_only=True))
        return path.name
    except Exception:
        return None


def collect_provenance(
    *,
    root: Path,
    loaded: Any,
    dataset_hash: str,
    config: dict[str, Any],
    seed: int,
    decoding: dict[str, Any],
    n_requested: int,
    n_actual: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tokenizer = loaded.tokenizer
    payload = {
        "protocol_version": PROTOCOL_VERSION,
        "git_commit": git_commit(root),
        "model_id": loaded.model_id,
        "model_revision": model_revision(loaded.model_id),
        "quantization": "nf4" if loaded.quantized else "none",
        "dtype": loaded.dtype,
        "tokenizer_class": type(tokenizer).__name__,
        "tokenizer_vocab_size": int(getattr(tokenizer, "vocab_size", 0) or 0),
        "dataset_hash": dataset_hash,
        "config_hash": sha256_json(config),
        "seed": seed,
        "decoding": decoding,
        "libraries": library_versions(),
        "device": str(loaded.device_info.device),
        "cuda": bool(loaded.device_info.cuda),
        "gpu_name": loaded.device_info.name,
        "n_requested": n_requested,
        "n_actual": n_actual,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "cpu_fallback": not loaded.device_info.cuda,
        "notes": list(loaded.notes),
    }
    if extra:
        payload.update(extra)
    return payload
