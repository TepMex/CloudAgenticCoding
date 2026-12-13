"""Выбор устройства: MPS, затем CUDA, иначе CPU."""

from __future__ import annotations

import torch


def select_device() -> torch.device:
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def device_name() -> str:
    return str(select_device())
