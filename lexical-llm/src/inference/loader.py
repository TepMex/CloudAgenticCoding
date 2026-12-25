from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import torch

from src.device import DeviceInfo, detect_device
from src.paths import ROOT


@dataclass
class LoadedRuntime:
    model: Any
    tokenizer: Any
    model_id: str
    device_info: DeviceInfo
    quantized: bool
    dtype: str
    backend: str
    notes: list[str] = field(default_factory=list)
    target_protocol: bool = False


_LOADED: LoadedRuntime | None = None


def resolve_model_id(cfg: dict[str, Any], info: DeviceInfo | None = None) -> str:
    info = info or detect_device(cfg.get("runtime", {}).get("device", "auto"))
    override = cfg.get("model", {}).get("force_id")
    if override:
        return str(override)
    if info.cuda or info.mps:
        return str(cfg.get("model", {}).get("target_id", "Qwen/Qwen3-4B"))
    # CPU: prefer 4B GGUF Q4 when llama.cpp is available; otherwise family fallback.
    return str(cfg.get("model", {}).get("cpu_fallback_id", "Qwen/Qwen3-0.6B"))


def _try_llama_cpp(cfg: dict[str, Any], info: DeviceInfo) -> LoadedRuntime | None:
    try:
        from huggingface_hub import hf_hub_download
        from llama_cpp import Llama
        from transformers import AutoTokenizer
    except Exception:
        return None
    repo = cfg.get("model", {}).get("gguf_repo", "Qwen/Qwen3-4B-GGUF")
    filename = cfg.get("model", {}).get("gguf_file", "Qwen3-4B-Q4_K_M.gguf")
    try:
        path = hf_hub_download(repo_id=repo, filename=filename, local_dir=str(ROOT / "models"))
        n_ctx = 2048
        llm = Llama(model_path=path, n_ctx=n_ctx, logits_all=True, verbose=False, n_threads=max(1, (__import__("os").cpu_count() or 2)))
        tokenizer = AutoTokenizer.from_pretrained(cfg["model"]["target_id"], trust_remote_code=True)
        if tokenizer.pad_token_id is None:
            tokenizer.pad_token = tokenizer.eos_token
        return LoadedRuntime(
            model=llm,
            tokenizer=tokenizer,
            model_id=f"{repo}:{filename}",
            device_info=info,
            quantized=True,
            dtype="q4_k_m",
            backend="llama.cpp",
            notes=["CPU llama.cpp Q4_K_M path; not RTX 5050 NF4 measurements"],
            target_protocol=False,
        )
    except Exception as exc:
        return LoadedRuntime(
            model=None,
            tokenizer=None,
            model_id="llama.cpp-failed",
            device_info=info,
            quantized=False,
            dtype="",
            backend="none",
            notes=[f"llama.cpp 4B load failed: {exc}"],
        )


def load_runtime(cfg: dict[str, Any], model_id: str | None = None) -> LoadedRuntime:
    global _LOADED
    if _LOADED is not None and _LOADED.model is not None and (model_id is None or _LOADED.model_id == model_id):
        return _LOADED

    from transformers import AutoModelForCausalLM, AutoTokenizer

    runtime = cfg.get("runtime", {})
    model_cfg = cfg.get("model", {})
    info = detect_device(runtime.get("device", "auto"))
    backend = runtime.get("backend", "auto")
    notes: list[str] = []

    if backend in {"auto", "llama.cpp"} and not info.cuda and model_id is None:
        llama = _try_llama_cpp(cfg, info)
        if llama is not None and llama.model is not None:
            _LOADED = llama
            return llama
        if llama is not None:
            notes.extend(llama.notes)

    chosen = model_id or resolve_model_id(cfg, info)
    tokenizer = AutoTokenizer.from_pretrained(chosen, trust_remote_code=bool(model_cfg.get("trust_remote_code", True)))
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    kwargs: dict[str, Any] = {"trust_remote_code": bool(model_cfg.get("trust_remote_code", True))}
    quantized = False
    dtype_name = "float32"
    target_protocol = False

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
            target_protocol = chosen == model_cfg.get("target_id", "Qwen/Qwen3-4B")
        except Exception as exc:
            notes.append(f"4-bit NF4 unavailable ({exc}); loading unquantized CUDA weights")
            kwargs["dtype"] = compute
            kwargs["device_map"] = "auto"
    elif info.mps:
        kwargs["dtype"] = torch.float16
        dtype_name = "float16"
        notes.append("Apple MPS path; quantization differs from CUDA NF4")
    else:
        notes.append("CUDA is unavailable")
        if chosen != model_cfg.get("target_id"):
            notes.append(f"CPU fallback model {chosen} instead of target {model_cfg.get('target_id')}")
            notes.append("Results from the fallback model are not Qwen3-4B 4-bit measurements")
        kwargs["dtype"] = torch.float32
        kwargs["low_cpu_mem_usage"] = True

    model = AutoModelForCausalLM.from_pretrained(chosen, **kwargs)
    if not info.cuda:
        model.to(info.device)
    model.eval()
    _LOADED = LoadedRuntime(
        model=model,
        tokenizer=tokenizer,
        model_id=chosen,
        device_info=info,
        quantized=quantized,
        dtype=dtype_name,
        backend="transformers",
        notes=notes,
        target_protocol=target_protocol,
    )
    return _LOADED


def unload_runtime() -> None:
    global _LOADED
    _LOADED = None
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
