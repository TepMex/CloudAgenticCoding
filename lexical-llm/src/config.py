from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.paths import CONFIGS


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    cfg_path = Path(path) if path else CONFIGS / "default.yaml"
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"invalid config: {cfg_path}")
    return data
