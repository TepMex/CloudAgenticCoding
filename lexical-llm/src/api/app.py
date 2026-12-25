from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.experiments.report import build_report, collect_aggregates
from src.paths import RESULTS

app = FastAPI(title="lexical-llm")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_RUNTIME = None


class GenerateIn(BaseModel):
    text: str
    profile_id: str = "V1000"
    experiment_id: str = "E05"
    penalty: float | None = None
    protected_terms: list[str] = []
    target_coverage: float | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "live_model": _RUNTIME is not None}


@app.get("/api/report")
def report() -> dict[str, Any]:
    path = RESULTS / "report.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return build_report()


@app.post("/api/generate")
def generate_one(body: GenerateIn) -> dict[str, Any]:
    global _RUNTIME
    from src.config import load_config
    from src.experiments.runner import run_one
    from src.inference.loader import load_runtime

    cfg = load_config()
    if _RUNTIME is None:
        _RUNTIME = load_runtime(cfg)
    item = {"id": "playground", "source": body.text, "protected_terms": body.protected_terms, "category": "playground", "kind": "sentence"}
    overrides = {}
    if body.penalty is not None:
        overrides["penalty"] = body.penalty
    if body.target_coverage is not None:
        overrides["target_coverage"] = body.target_coverage
    return run_one(
        _RUNTIME,
        body.experiment_id,
        item,
        body.profile_id,
        seed=42,
        max_new_tokens=int(cfg.get("sampling", {}).get("max_new_tokens", 128)),
        temperature=float(cfg.get("sampling", {}).get("temperature", 0.0)),
        overrides=overrides,
        record_steps=True,
    )
