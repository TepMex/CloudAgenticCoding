from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from polyglot.config import load_config
from polyglot.device import detect_device
from polyglot.experiments.prompts import chat_prompt
from polyglot.masks.language import build_language_masks
from polyglot.model.loader import load_model
from polyglot.paths import DATASETS_V2_NATURAL, DATASETS_V2_SYNTHETIC, RESULTS_V2, ROOT, ensure_dirs
from polyglot.tokenizer.analyze import analyze_tokenizer
from polyglot.v2.datasets import dataset_hash_for, prepare_natural_corpora
from polyglot.v2.provenance import collect_provenance, sha256_json
from polyglot.v2.store import StoreV2
from polyglot.v2.suites import resolve_n


@dataclass
class ContextV2:
    cfg: dict[str, Any]
    loaded: Any
    masks: Any
    records: list
    store: StoreV2
    suite: str
    seed: int
    device_name: str
    dataset_hash: str
    provenance: dict[str, Any] = field(default_factory=dict)


def build_context_v2(suite: str, cfg: dict[str, Any] | None = None, *, prepare_natural: bool = False) -> ContextV2:
    ensure_dirs()
    cfg = cfg or load_config()
    if prepare_natural and not (DATASETS_V2_NATURAL / "xnli_parallel.jsonl").exists():
        prepare_natural_corpora()
    loaded = load_model(cfg)
    analyzed = analyze_tokenizer(loaded.tokenizer, loaded.model_id, reuse=True)
    records = analyzed["records"]
    vocab = int(loaded.model.get_input_embeddings().weight.shape[0])
    masks = build_language_masks(records, vocab, loaded.device_info.device)
    synth_files = sorted(DATASETS_V2_SYNTHETIC.glob("*.jsonl"))
    natural_files = sorted(DATASETS_V2_NATURAL.glob("*.jsonl"))
    dhash = dataset_hash_for(synth_files + natural_files)
    seed = int(cfg.get("sampling", {}).get("seed", 42))
    device_name = "cuda" if loaded.device_info.cuda else "cpu"
    provenance = collect_provenance(
        root=ROOT,
        loaded=loaded,
        dataset_hash=dhash,
        config=cfg,
        seed=seed,
        decoding={"temperature": 0.0, "max_new_tokens": cfg.get("sampling", {}).get("max_new_tokens", 64)},
        n_requested=0,
        n_actual=0,
        extra={"suite": suite},
    )
    (RESULTS_V2 / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    return ContextV2(
        cfg=cfg,
        loaded=loaded,
        masks=masks,
        records=records,
        store=StoreV2(),
        suite=suite,
        seed=seed,
        device_name=device_name,
        dataset_hash=dhash,
        provenance=provenance,
    )


def n_plan(ctx: ContextV2, available: int, *, generative: bool) -> dict[str, Any]:
    return resolve_n(ctx.suite, available, device=ctx.device_name, generative=generative)


def prompt_chat(ctx: ContextV2, text: str) -> str:
    return chat_prompt(ctx.loaded.tokenizer, text, enable_thinking=False)


def save_experiment(exp_id: str, payload: dict[str, Any]) -> None:
    ensure_dirs()
    path = RESULTS_V2 / "experiments" / f"{exp_id}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
