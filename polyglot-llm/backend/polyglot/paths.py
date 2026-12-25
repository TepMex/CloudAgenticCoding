from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs"
DATASETS = ROOT / "datasets"
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"
FRONTEND = ROOT / "frontend"
DIST = ROOT / "dist"


def ensure_dirs() -> None:
    for path in (RESULTS, REPORTS, DATASETS, RESULTS / "tokenizer", RESULTS / "experiments"):
        path.mkdir(parents=True, exist_ok=True)
