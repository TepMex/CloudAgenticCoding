from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from polyglot.paths import DATASETS, DATASETS_V2_SYNTHETIC, RESULTS, ROOT
from polyglot.v2.datasets import load_synthetic, synthetic_manifest


def run_audit() -> dict[str, Any]:
    findings = []
    cloze_path = DATASETS / "cloze_e09.json"
    if cloze_path.exists():
        cloze = json.loads(cloze_path.read_text(encoding="utf-8"))
        golds = {(row["gold"]["ru"], row["gold"]["zh"], row["gold"]["en"]) for row in cloze}
        findings.append(
            {
                "id": "e09_pseudoreplication",
                "n_rows": len(cloze),
                "n_unique_gold": len(golds),
                "severity": "high",
            }
        )
    bench = DATASETS / "benchmark_full.json"
    if bench.exists():
        items = json.loads(bench.read_text(encoding="utf-8"))
        prompts = {item["prompts"]["ru"].split(" [")[0] for item in items}
        findings.append({"id": "benchmark_prompt_stems", "n_items": len(items), "n_ru_stems": len(prompts), "severity": "high"})
    v1_e09 = RESULTS / "experiments" / "E09.json"
    if v1_e09.exists():
        payload = json.loads(v1_e09.read_text(encoding="utf-8"))
        findings.append(
            {
                "id": "v1_e09_status",
                "status": payload.get("hypothesis_status"),
                "n": (payload.get("metrics") or {}).get("n"),
                "severity": "high",
            }
        )
    synth = {}
    if (DATASETS_V2_SYNTHETIC / "manifest.json").exists():
        synth = synthetic_manifest()
        translation = load_synthetic("E09_translation.jsonl")
        synth["e09_unique_concepts"] = len({row["concept_id"] for row in translation})
    report = {
        "root": str(ROOT),
        "findings": findings,
        "synthetic_manifest": synth,
        "v1_results_preserved": (RESULTS / "experiments" / "E00.json").exists(),
    }
    out = RESULTS / "v2" / "audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
