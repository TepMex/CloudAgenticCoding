from __future__ import annotations

from src.strategies.base import StrategyConfig

EXPERIMENT_IDS = [f"E{i:02d}" for i in range(0, 23)]

SOFT_PENALTIES = {
    "E03": 0.5,
    "E04": 1.0,
    "E05": 2.0,
    "E06": 3.0,
    "E07": 5.0,
    "E08": 8.0,
}


def config_for(experiment_id: str, overrides: dict | None = None) -> StrategyConfig:
    eid = experiment_id.upper()
    overrides = overrides or {}
    if eid == "E00":
        cfg = StrategyConfig(experiment_id=eid, mode="copy")
    elif eid == "E01":
        cfg = StrategyConfig(experiment_id=eid, mode="none")
    elif eid == "E02":
        cfg = StrategyConfig(experiment_id=eid, mode="hard")
    elif eid in SOFT_PENALTIES:
        cfg = StrategyConfig(experiment_id=eid, mode="soft", penalty=SOFT_PENALTIES[eid])
    elif eid == "E09":
        cfg = StrategyConfig(experiment_id=eid, mode="proportional", penalty=overrides.get("penalty", 3.0))
    elif eid == "E10":
        cfg = StrategyConfig(experiment_id=eid, mode="normalized", penalty=overrides.get("penalty", 5.0))
    elif eid == "E11":
        cfg = StrategyConfig(experiment_id=eid, mode="dynamic")
    elif eid == "E12":
        cfg = StrategyConfig(
            experiment_id=eid,
            mode="continuous",
            lambda_max=float(overrides.get("lambda_max", 8.0)),
            gamma=float(overrides.get("gamma", 1.0)),
        )
    elif eid == "E13":
        cfg = StrategyConfig(experiment_id=eid, mode="hard", allow_fallback_soft=True)
    elif eid == "E14":
        cfg = StrategyConfig(experiment_id=eid, mode="soft", penalty=float(overrides.get("penalty", 5.0)))
    elif eid == "E15":
        cfg = StrategyConfig(experiment_id=eid, mode="soft", penalty=float(overrides.get("penalty", 5.0)))
    elif eid == "E16":
        cfg = StrategyConfig(experiment_id=eid, mode="word", word_hard=bool(overrides.get("word_hard", True)), penalty=5.0)
    elif eid == "E17":
        cfg = StrategyConfig(experiment_id=eid, mode="familiarity", penalty=5.0, alpha=float(overrides.get("alpha", 1.0)))
    elif eid == "E18":
        cfg = StrategyConfig(experiment_id=eid, mode="budget", target_coverage=float(overrides.get("target_coverage", 0.99)))
    elif eid == "E19":
        cfg = StrategyConfig(experiment_id=eid, mode="hard")
    elif eid == "E20":
        cfg = StrategyConfig(experiment_id=eid, mode="soft", penalty=3.0)
    elif eid == "E21":
        cfg = StrategyConfig(experiment_id=eid, mode=overrides.get("mode", "none"), penalty=float(overrides.get("penalty", 0.0)))
    elif eid == "E22":
        cfg = StrategyConfig(experiment_id=eid, mode=overrides.get("mode", "dynamic"), penalty=float(overrides.get("penalty", 5.0)))
    else:
        raise KeyError(eid)
    for key, value in overrides.items():
        if hasattr(cfg, key):
            setattr(cfg, key, value)
    return cfg
