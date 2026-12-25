from __future__ import annotations

import os
from dataclasses import dataclass

import torch


@dataclass
class DeviceInfo:
    device: torch.device
    cuda: bool
    mps: bool
    bf16: bool
    name: str
    total_vram_gb: float | None
    cpu_ram_gb: float | None


def detect_device(requested: str = "auto") -> DeviceInfo:
    cuda = torch.cuda.is_available()
    mps = bool(getattr(torch.backends, "mps", None) and torch.backends.mps.is_available())
    if requested == "cpu":
        device = torch.device("cpu")
        cuda = False
        mps = False
    elif requested == "cuda":
        if not cuda:
            raise RuntimeError("CUDA requested but not available")
        device = torch.device("cuda")
        mps = False
    elif requested == "mps":
        if not mps:
            raise RuntimeError("MPS requested but not available")
        device = torch.device("mps")
        cuda = False
    else:
        if cuda:
            device = torch.device("cuda")
        elif mps:
            device = torch.device("mps")
        else:
            device = torch.device("cpu")

    bf16 = bool(cuda and torch.cuda.is_bf16_supported())
    if cuda:
        name = torch.cuda.get_device_name(0)
        vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    elif mps:
        name = "apple-mps"
        vram = None
    else:
        name = "cpu"
        vram = None
    ram = None
    try:
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024**3)
    except (ValueError, OSError, AttributeError):
        ram = None
    return DeviceInfo(
        device=device,
        cuda=cuda,
        mps=mps,
        bf16=bf16,
        name=name,
        total_vram_gb=vram,
        cpu_ram_gb=ram,
    )


def peak_memory_bytes(device: torch.device) -> int:
    if device.type == "cuda":
        return int(torch.cuda.max_memory_allocated(device))
    try:
        import resource

        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)
    except Exception:
        return 0


def reset_peak_memory(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
        torch.cuda.empty_cache()
