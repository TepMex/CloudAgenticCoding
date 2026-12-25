from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from polyglot.paths import CONFIGS, ROOT


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"YAML root must be a mapping: {path}")
    return data


def load_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or (CONFIGS / "default.yaml")
    cfg = load_yaml(cfg_path)
    cfg["_root"] = str(ROOT)
    cfg["_config_path"] = str(cfg_path)
    return cfg
