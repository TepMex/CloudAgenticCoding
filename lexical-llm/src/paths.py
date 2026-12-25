from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATASETS = DATA / "datasets"
KEYS = DATA / "keys"
PROFILES = DATA / "profiles"
CONFIGS = ROOT / "configs"
RESULTS = ROOT / "results"
RAW = RESULTS / "raw"
AGGREGATED = RESULTS / "aggregated"
EXAMPLES = RESULTS / "examples"
CACHE = RESULTS / "cache"
TOKENIZER_DIR = RESULTS / "tokenizer"
WEB = ROOT / "web"
DIST = ROOT / "dist"
PERSONAL_DIR = ROOT / "profiles" / "personal"


def ensure_dirs() -> None:
    for path in (RESULTS, RAW, AGGREGATED, EXAMPLES, CACHE, TOKENIZER_DIR, PERSONAL_DIR):
        path.mkdir(parents=True, exist_ok=True)
