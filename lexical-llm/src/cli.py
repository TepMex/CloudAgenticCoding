from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from src.config import load_config
from src.data import verify_dataset
from src.device import detect_device
from src.experiments.evaluate import evaluate_all
from src.experiments.report import build_report
from src.experiments.runner import run_phase
from src.inference.loader import load_runtime, resolve_model_id
from src.paths import RESULTS, ensure_dirs
from src.tokenizer.analyze import analyze_tokenizer
from src.vocabulary.importer import import_vocabulary, save_personal_profile
from src.paths import PERSONAL_DIR


def cmd_doctor(_: argparse.Namespace) -> int:
    ensure_dirs()
    cfg = load_config()
    info = detect_device(cfg.get("runtime", {}).get("device", "auto"))
    report: dict[str, Any] = {
        "python": sys.version,
        "device": str(info.device),
        "cuda": info.cuda,
        "mps": info.mps,
        "gpu_name": info.name,
        "vram_gb": info.total_vram_gb,
        "ram_gb": info.cpu_ram_gb,
        "target_model": cfg["model"]["target_id"],
        "resolved_model": resolve_model_id(cfg, info),
        "notes": [],
        "target_protocol": False,
    }
    try:
        import bitsandbytes  # noqa: F401

        report["bitsandbytes"] = True
    except Exception:
        report["bitsandbytes"] = False
        report["notes"].append("bitsandbytes is not available")
    if not info.cuda:
        report["notes"].append("Target RTX 5050 / NF4 path is unavailable")
        report["notes"].append("Fallback measurements are not Qwen3-4B 4-bit GPU results")
    try:
        loaded = load_runtime(cfg)
        report["model_id"] = loaded.model_id
        report["quantized"] = loaded.quantized
        report["dtype"] = loaded.dtype
        report["backend"] = loaded.backend
        report["notes"].extend(loaded.notes)
        report["target_protocol"] = loaded.target_protocol
        report["load_ok"] = True
    except Exception as exc:
        report["load_ok"] = False
        report["load_error"] = str(exc)
    (RESULTS / "doctor.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("load_ok") else 1


def cmd_prepare(args: argparse.Namespace) -> int:
    fingerprint = verify_dataset()
    payload = {"ok": True, "fingerprint": fingerprint, "note": "Frozen dataset verified; splits were not regenerated."}
    if args.import_vocab:
        data = import_vocabulary(args.import_vocab)
        dest = PERSONAL_DIR / "PERSONAL.json"
        save_personal_profile(data, dest)
        payload["personal_profile"] = str(dest)
        payload["n_characters"] = len(data.get("known_characters") or [])
        payload["n_words"] = len(data.get("known_words") or [])
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    cfg = load_config()
    from transformers import AutoTokenizer

    model_id = cfg["model"]["target_id"]
    tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=True)
    result = analyze_tokenizer(tokenizer, model_id, reuse=not args.force)
    print(json.dumps(result["stats"], ensure_ascii=False, indent=2)[:8000])
    print("cached" if result["cached"] else "computed")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    experiments = args.experiments.split(",") if args.experiments else None
    profiles = args.profiles.split(",") if args.profiles else None
    summary = run_phase(
        args.phase,
        experiments=experiments,
        profiles=profiles,
        resume=not args.no_resume,
        record_steps=not args.no_steps,
        limit=args.limit,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:8000])
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    summary = evaluate_all(semantic=not args.no_semantic)
    print(json.dumps({"n_runs": summary["n_runs"]}, ensure_ascii=False, indent=2))
    return 0


def cmd_report(_: argparse.Namespace) -> int:
    payload = build_report()
    print(json.dumps({"n_runs": len(payload["runs"]), "hypotheses": payload["hypotheses"]}, ensure_ascii=False, indent=2)[:8000])
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("src.api.app:app", host=args.host, port=args.port, reload=False)
    return 0


def cmd_run_all(args: argparse.Namespace) -> int:
    cmd_prepare(argparse.Namespace(import_vocab=None))
    cmd_analyze(argparse.Namespace(force=False))
    for phase in ("smoke", "development", "optimization", "final", "literary"):
        if args.until and phase != args.until:
            run_phase(phase, resume=args.resume)
            if phase == args.until:
                break
        else:
            run_phase(phase, resume=args.resume)
            if args.until == phase:
                break
    evaluate_all(semantic=True)
    build_report()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lexical-llm")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor")
    p_prep = sub.add_parser("prepare")
    p_prep.add_argument("--import-vocab")
    p_an = sub.add_parser("analyze-tokenizer")
    p_an.add_argument("--force", action="store_true")
    p_run = sub.add_parser("run")
    p_run.add_argument("--phase", required=True, choices=["smoke", "development", "optimization", "final", "literary"])
    p_run.add_argument("--experiments")
    p_run.add_argument("--profiles")
    p_run.add_argument("--limit", type=int)
    p_run.add_argument("--no-resume", action="store_true")
    p_run.add_argument("--no-steps", action="store_true")
    p_eval = sub.add_parser("evaluate")
    p_eval.add_argument("--no-semantic", action="store_true")
    sub.add_parser("report")
    p_serve = sub.add_parser("serve")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    p_all = sub.add_parser("run-all")
    p_all.add_argument("--resume", action="store_true")
    p_all.add_argument("--until", choices=["smoke", "development", "optimization", "final", "literary"])

    args = parser.parse_args(argv)
    return {
        "doctor": cmd_doctor,
        "prepare": cmd_prepare,
        "analyze-tokenizer": cmd_analyze,
        "run": cmd_run,
        "evaluate": cmd_evaluate,
        "report": cmd_report,
        "serve": cmd_serve,
        "run-all": cmd_run_all,
    }[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
