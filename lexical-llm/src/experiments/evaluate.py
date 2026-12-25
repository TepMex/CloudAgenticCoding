from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.config import load_config
from src.data import key_index, load_split
from src.evaluation.facts import score_facts
from src.evaluation.quality import automatic_quality
from src.evaluation.semantic import cosine_similarity, unload_embedder
from src.evaluation.stats import spearman, summarize
from src.inference.loader import unload_runtime
from src.paths import AGGREGATED, RAW, ensure_dirs


def _iter_raw() -> list[Path]:
    if not RAW.exists():
        return []
    return sorted(RAW.rglob("*.json"))


def evaluate_all(*, semantic: bool = True) -> dict[str, Any]:
    ensure_dirs()
    cfg = load_config()
    embed_id = cfg.get("eval", {}).get("embedding_model", "BAAI/bge-small-zh-v1.5")
    unload_runtime()
    keys = {}
    for split in ("smoke", "dev", "test"):
        keys.update(key_index(split))
    reports = []
    for path in _iter_raw():
        blob = json.loads(path.read_text(encoding="utf-8"))
        items_out = []
        for row in blob.get("items", []):
            facts = keys.get(row["id"], {}).get("facts") or []
            fact = score_facts(row["source"], row.get("output") or "", facts)
            quality = automatic_quality(row["source"], row.get("output") or "", row.get("stopped_reason") or "")
            sim = cosine_similarity(row["source"], row.get("output") or "", embed_id) if semantic else None
            metrics = dict(row.get("metrics") or {})
            metrics.update(
                {
                    "fact_preservation": fact["fact_preservation"],
                    "semantic_similarity": sim,
                    **quality,
                }
            )
            items_out.append({**{k: v for k, v in row.items() if k != "steps"}, "facts": fact, "metrics": metrics, "n_steps": len(row.get("steps") or [])})
        agg = aggregate_items(items_out)
        report = {"path": str(path), "config": blob.get("config"), "aggregate": agg, "items": items_out, "runtime_notes": blob.get("runtime_notes")}
        reports.append(report)
        out = AGGREGATED / path.parent.name / path.name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    unload_embedder()
    summary = {"n_runs": len(reports), "runs": [{"config": r["config"], "aggregate": r["aggregate"]} for r in reports]}
    (AGGREGATED / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def aggregate_items(items: list[dict[str, Any]]) -> dict[str, Any]:
    def col(name: str) -> list[float]:
        vals = []
        for item in items:
            value = (item.get("metrics") or {}).get(name)
            if isinstance(value, (int, float)):
                vals.append(float(value))
        return vals

    pressures = col("mean_constraint_pressure")
    fact_loss = [1.0 - x for x in col("fact_preservation")]
    return {
        "n": len(items),
        "character_coverage": summarize(col("character_coverage")),
        "word_coverage": summarize(col("jieba_word_coverage") or col("word_coverage")),
        "fact_preservation": summarize(col("fact_preservation")),
        "semantic_similarity": summarize(col("semantic_similarity")),
        "length_ratio": summarize(col("length_ratio")),
        "degraded_rate": (sum(1 for item in items if (item.get("metrics") or {}).get("degraded")) / len(items)) if items else None,
        "empty_rate": (sum(1 for item in items if (item.get("metrics") or {}).get("empty")) / len(items)) if items else None,
        "latin_rate": (sum(1 for item in items if re.search(r"[A-Za-z]", item.get("output") or "")) / len(items)) if items else None,
        "han_leak_rate": (sum(1 for item in items if (item.get("metrics") or {}).get("unknown_characters")) / len(items)) if items else None,
        "mean_constraint_pressure": summarize(pressures),
        "pressure_vs_fact_loss": spearman(pressures, fact_loss) if pressures and fact_loss else None,
        "tokens_per_second": summarize(col("tokens_per_second")),
    }
