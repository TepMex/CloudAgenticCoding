from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import torch

from polyglot.device import DeviceInfo, detect_device


@dataclass
class LoadedModel:
    model: Any
    tokenizer: Any
    model_id: str
    device_info: DeviceInfo
    quantized: bool
    dtype: str
    notes: list[str]


_LOADED: LoadedModel | None = None


def resolve_model_id(cfg: dict[str, Any], device_info: DeviceInfo | None = None) -> str:
    info = device_info or detect_device(cfg.get("runtime", {}).get("device", "auto"))
    target = cfg.get("model", {}).get("target_id", "Qwen/Qwen3-4B")
    fallback = cfg.get("model", {}).get("cpu_fallback_id", "Qwen/Qwen3-0.6B")
    override = cfg.get("model", {}).get("force_id")
    if override:
        return str(override)
    if info.cuda:
        return str(target)
    return str(fallback)


def load_model(cfg: dict[str, Any], model_id: str | None = None) -> LoadedModel:
    global _LOADED
    if _LOADED is not None and (model_id is None or _LOADED.model_id == model_id):
        return _LOADED

    from transformers import AutoModelForCausalLM, AutoTokenizer

    runtime = cfg.get("runtime", {})
    model_cfg = cfg.get("model", {})
    info = detect_device(runtime.get("device", "auto"))
    chosen = model_id or resolve_model_id(cfg, info)
    notes: list[str] = []
    quantized = False
    dtype_name = "float32"

    tokenizer = AutoTokenizer.from_pretrained(chosen, trust_remote_code=bool(model_cfg.get("trust_remote_code", True)))
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    kwargs: dict[str, Any] = {"trust_remote_code": bool(model_cfg.get("trust_remote_code", True))}
    if info.cuda:
        compute = torch.bfloat16 if info.bf16 else torch.float16
        dtype_name = "bfloat16" if info.bf16 else "float16"
        try:
            from transformers import BitsAndBytesConfig

            bnb = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=compute,
                bnb_4bit_use_double_quant=True,
            )
            kwargs["quantization_config"] = bnb
            kwargs["device_map"] = "auto"
            quantized = True
        except Exception as exc:
            notes.append(f"4-bit NF4 unavailable ({exc}); loading unquantized weights on CUDA")
            kwargs["dtype"] = compute
            kwargs["device_map"] = "auto"
    else:
        notes.append("CUDA is unavailable; running on CPU without bitsandbytes NF4")
        if chosen != model_cfg.get("target_id", "Qwen/Qwen3-4B"):
            notes.append(f"CPU fallback model {chosen} instead of target {model_cfg.get('target_id')}")
        kwargs["dtype"] = torch.float32
        dtype_name = "float32"

    model = AutoModelForCausalLM.from_pretrained(chosen, **kwargs)
    if not info.cuda:
        model.to(info.device)
    model.eval()
    _LOADED = LoadedModel(
        model=model,
        tokenizer=tokenizer,
        model_id=chosen,
        device_info=info,
        quantized=quantized,
        dtype=dtype_name,
        notes=notes,
    )
    return _LOADED


def unload_model() -> None:
    global _LOADED
    _LOADED = None
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
