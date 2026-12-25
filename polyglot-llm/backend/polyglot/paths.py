from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs"
DATASETS = ROOT / "datasets"
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"
FRONTEND = ROOT / "frontend"
DIST = ROOT / "dist"
DATASETS_V2_SYNTHETIC = DATASETS / "v2_synthetic"
DATASETS_V2_NATURAL = DATASETS / "v2_natural"
RESULTS_V2 = RESULTS / "v2"


def ensure_dirs() -> None:
    for path in (
        RESULTS,
        REPORTS,
        DATASETS,
        RESULTS / "tokenizer",
        RESULTS / "experiments",
        DATASETS_V2_SYNTHETIC,
        DATASETS_V2_NATURAL,
        RESULTS_V2,
        RESULTS_V2 / "experiments",
        RESULTS_V2 / "cache",
        RESULTS_V2 / "samples",
    ):
        path.mkdir(parents=True, exist_ok=True)
