from __future__ import annotations

from typing import Any

SUITE_SIZES = {
    "smoke": 5,
    "pilot": 30,
    "screening": 100,
    "research": 500,
    "extended": 1000,
}

# CPU caps keep a run finite while recording requested vs actual n.
CPU_CAPS = {
    "smoke": 5,
    "pilot": 12,
    "screening": 24,
    "research": 32,
    "extended": 32,
}

GENERATIVE_CPU_CAPS = {
    "smoke": 5,
    "pilot": 8,
    "screening": 8,
    "research": 8,
    "extended": 8,
}


def requested_n(suite: str) -> int:
    if suite not in SUITE_SIZES:
        raise ValueError(f"unknown suite {suite}; expected one of {sorted(SUITE_SIZES)}")
    return SUITE_SIZES[suite]


def resolve_n(suite: str, available: int, *, device: str, generative: bool = False) -> dict[str, Any]:
    requested = requested_n(suite)
    actual = min(requested, available)
    reason = None
    if device == "cpu":
        cap = (GENERATIVE_CPU_CAPS if generative else CPU_CAPS)[suite]
        if actual > cap:
            actual = cap
            reason = f"cpu_budget_cap_{cap}"
    if actual < requested and reason is None:
        reason = "available_items_lt_requested"
    return {
        "suite": suite,
        "n_requested": requested,
        "n_actual": actual,
        "n_available": available,
        "reduction_reason": reason,
        "device": device,
        "generative": generative,
        "confirmatory_allowed": suite in {"screening", "research", "extended"} and actual >= 100,
    }
