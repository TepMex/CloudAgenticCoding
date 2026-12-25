from __future__ import annotations

import json
import time
from typing import Any, Callable

from polyglot.paths import RESULTS, RESULTS_V2, ROOT
from polyglot.v2.audit import run_audit
from polyglot.v2.context import ContextV2, build_context_v2, save_experiment
from polyglot.v2.datasets import prepare_natural_corpora
from polyglot.v2.e02 import run_e02
from polyglot.v2.e03 import run_e03
from polyglot.v2.e08 import run_e08
from polyglot.v2.e09 import run_e09
from polyglot.v2.e11 import run_e11
from polyglot.v2.e13 import run_e13
from polyglot.v2.e18 import run_e18
from polyglot.v2.e19 import run_e19
from polyglot.v2.report import write_research_v2


RUNNERS: dict[str, Callable[[ContextV2], dict[str, Any]]] = {
    "E02": run_e02,
    "E02V2": run_e02,
    "E03": run_e03,
    "E03V2": run_e03,
    "E08": run_e08,
    "E08V2": run_e08,
    "E09": run_e09,
    "E09V2": run_e09,
    "E11": run_e11,
    "E11V2": run_e11,
    "E13": run_e13,
    "E13V2": run_e13,
    "E18": run_e18,
    "E18V2": run_e18,
    "E19": run_e19,
}

PRIORITY = ["E11", "E09", "E02", "E08", "E03", "E18", "E13", "E19"]


def normalize_exp(exp_id: str) -> str:
    key = exp_id.upper().replace("-", "")
    if key not in RUNNERS:
        raise ValueError(f"unknown v2 experiment {exp_id}")
    return key


def run_experiment_v2(exp_id: str, suite: str = "pilot", ctx: ContextV2 | None = None) -> dict[str, Any]:
    ctx = ctx or build_context_v2(suite, prepare_natural=True)
    key = normalize_exp(exp_id)
    t0 = time.perf_counter()
    payload = RUNNERS[key](ctx)
    payload["elapsed_s_runner"] = time.perf_counter() - t0
    save_experiment(payload["experiment_id"], payload)
    return payload


def run_all_v2(suite: str = "pilot", experiments: list[str] | None = None, budget_hours: float | None = None) -> list[dict[str, Any]]:
    ctx = build_context_v2(suite, prepare_natural=True)
    ids = experiments or PRIORITY
    out = []
    t0 = time.perf_counter()
    budget_s = None if budget_hours is None else budget_hours * 3600
    for exp_id in ids:
        if budget_s is not None and (time.perf_counter() - t0) > budget_s:
            break
        out.append(run_experiment_v2(exp_id, suite=suite, ctx=ctx))
    write_research_v2()
    return out


def resume_v2(suite: str = "pilot") -> list[str]:
    done = set()
    exp_dir = RESULTS_V2 / "experiments"
    if exp_dir.exists():
        done = {p.stem.replace("v2", "").replace("V2", "") for p in exp_dir.glob("E*.json")}
        done |= {p.stem for p in exp_dir.glob("E*.json")}
    pending = []
    for exp in PRIORITY:
        names = {exp, f"{exp}v2", f"{exp}V2", "E19" if exp == "E19" else f"{exp}v2"}
        if not any((exp_dir / f"{name}.json").exists() for name in (f"{exp}v2", exp, f"{exp}V2")):
            pending.append(exp)
    ctx = build_context_v2(suite, prepare_natural=True)
    for exp in pending:
        run_experiment_v2(exp, suite=suite, ctx=ctx)
    write_research_v2()
    return pending


def compare_protocols() -> dict[str, Any]:
    v1 = {}
    v2 = {}
    v1_dir = RESULTS / "experiments"
    v2_dir = RESULTS_V2 / "experiments"
    if v1_dir.exists():
        for path in sorted(v1_dir.glob("E*.json")):
            v1[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    if v2_dir.exists():
        for path in sorted(v2_dir.glob("E*.json")):
            v2[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    payload = {
        "v1_experiments": {k: {"status": v.get("hypothesis_status"), "suite": v.get("suite"), "model_id": v.get("model_id")} for k, v in v1.items()},
        "v2_experiments": {k: {"status": v.get("hypothesis_status"), "suite": v.get("suite"), "model_id": v.get("model_id"), "preliminary": v.get("preliminary")} for k, v in v2.items()},
        "note": "v1 and v2 are different protocols; numerical comparison is descriptive only.",
    }
    (RESULTS_V2 / "compare_v1_v2.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def prepare_v2() -> dict[str, Any]:
    audit = run_audit()
    natural = prepare_natural_corpora()
    return {"audit": audit, "natural": natural, "synthetic_dir": "datasets/v2_synthetic"}
