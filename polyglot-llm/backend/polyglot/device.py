from __future__ import annotations

import os
from dataclasses import dataclass

import torch


@dataclass
class DeviceInfo:
    device: torch.device
    cuda: bool
    bf16: bool
    name: str
    total_vram_gb: float | None
    cpu_ram_gb: float | None


def detect_device(requested: str = "auto") -> DeviceInfo:
    cuda = torch.cuda.is_available()
    if requested == "cpu":
        device = torch.device("cpu")
        cuda = False
    elif requested == "cuda":
        if not cuda:
            raise RuntimeError("CUDA requested but not available")
        device = torch.device("cuda")
    else:
        device = torch.device("cuda" if cuda else "cpu")

    bf16 = bool(cuda and torch.cuda.is_bf16_supported())
    name = torch.cuda.get_device_name(0) if cuda else "cpu"
    vram = None
    if cuda:
        props = torch.cuda.get_device_properties(0)
        vram = props.total_memory / (1024**3)
    ram = None
    try:
        pages = os.sysconf("SC_PAGE_SIZE")
        phys = os.sysconf("SC_PHYS_PAGES")
        ram = pages * phys / (1024**3)
    except (ValueError, OSError, AttributeError):
        ram = None
    return DeviceInfo(device=device, cuda=cuda, bf16=bf16, name=name, total_vram_gb=vram, cpu_ram_gb=ram)


def peak_memory_bytes(device: torch.device) -> int:
    if device.type == "cuda":
        return int(torch.cuda.max_memory_allocated(device))
    try:
        import resource

        usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux reports kilobytes.
        return int(usage * 1024)
    except Exception:
        return 0


def reset_peak_memory(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
        torch.cuda.empty_cache()
