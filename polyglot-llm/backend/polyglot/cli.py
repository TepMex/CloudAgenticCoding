from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from polyglot.analysis.report import collect_results, write_research_markdown
from polyglot.benchmarks.build import prepare_datasets
from polyglot.config import load_config
from polyglot.device import detect_device
from polyglot.experiments.runner import EXPERIMENT_IDS, run_all, run_experiment
from polyglot.model.loader import load_model, resolve_model_id
from polyglot.paths import RESULTS, ensure_dirs
from polyglot.tokenizer.analyze import analyze_tokenizer


def cmd_doctor(_: argparse.Namespace) -> int:
    ensure_dirs()
    cfg = load_config()
    info = detect_device(cfg.get("runtime", {}).get("device", "auto"))
    report: dict[str, Any] = {
        "python": sys.version,
        "device": str(info.device),
        "cuda": info.cuda,
        "gpu_name": info.name,
        "bf16": info.bf16,
        "vram_gb": info.total_vram_gb,
        "ram_gb": info.cpu_ram_gb,
        "target_model": cfg["model"]["target_id"],
        "resolved_model": resolve_model_id(cfg, info),
        "notes": [],
    }
    try:
        import bitsandbytes  # noqa: F401

        report["bitsandbytes"] = True
    except Exception:
        report["bitsandbytes"] = False
        report["notes"].append("bitsandbytes is not available")
    if not info.cuda:
        report["notes"].append("Target RTX 5050 / NF4 path is unavailable; CPU fallback will be used")
        report["notes"].append("Results from the fallback model are not Qwen3-4B 4-bit measurements")
    try:
        loaded = load_model(cfg)
        report["model_id"] = loaded.model_id
        report["quantized"] = loaded.quantized
        report["dtype"] = loaded.dtype
        report["notes"].extend(loaded.notes)
        report["load_ok"] = True
    except Exception as exc:
        report["load_ok"] = False
        report["load_error"] = str(exc)
    (RESULTS / "doctor.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("load_ok") else 1


def cmd_analyze(args: argparse.Namespace) -> int:
    cfg = load_config()
    loaded = load_model(cfg)
    result = analyze_tokenizer(loaded.tokenizer, loaded.model_id, reuse=not args.force)
    print(json.dumps(result["stats"], ensure_ascii=False, indent=2))
    print("cached" if result["cached"] else "computed")
    return 0


def cmd_prepare(_: argparse.Namespace) -> int:
    manifest = prepare_datasets()
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    payload = run_experiment(args.experiment, suite=args.suite)
    print(json.dumps({"experiment": args.experiment, "status": payload.get("hypothesis_status"), "metrics": payload.get("metrics")}, ensure_ascii=False, indent=2)[:4000])
    return 0


def cmd_run_all(args: argparse.Namespace) -> int:
    ids = args.experiments.split(",") if args.experiments else EXPERIMENT_IDS
    run_all(suite=args.suite, experiments=ids)
    write_research_markdown()
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    # Sample-level resume is handled by SQLite; rerun unfinished experiments.
    done = set()
    exp_dir = RESULTS / "experiments"
    if exp_dir.exists():
        done = {p.stem for p in exp_dir.glob("E*.json")}
    pending = [exp for exp in EXPERIMENT_IDS if exp not in done]
    print("pending", pending)
    for exp in pending:
        run_experiment(exp, suite=args.suite)
    write_research_markdown()
    return 0


def cmd_report(_: argparse.Namespace) -> int:
    path = write_research_markdown(collect_results())
    print(path)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("polyglot.api.app:app", host=args.host, port=args.port, reload=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="polyglot")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    p_an = sub.add_parser("analyze-tokenizer")
    p_an.add_argument("--force", action="store_true")
    sub.add_parser("prepare-datasets")
    p_run = sub.add_parser("run")
    p_run.add_argument("experiment")
    p_run.add_argument("--suite", default="pilot")
    p_all = sub.add_parser("run-all")
    p_all.add_argument("--suite", default="pilot")
    p_all.add_argument("--experiments", default="")
    p_res = sub.add_parser("resume")
    p_res.add_argument("--suite", default="pilot")
    sub.add_parser("report")
    p_serve = sub.add_parser("serve")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    commands = {
        "doctor": cmd_doctor,
        "analyze-tokenizer": cmd_analyze,
        "prepare-datasets": cmd_prepare,
        "run": cmd_run,
        "run-all": cmd_run_all,
        "resume": cmd_resume,
        "report": cmd_report,
        "serve": cmd_serve,
    }
    return commands[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
