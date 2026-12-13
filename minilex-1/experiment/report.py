"""Сборка данных интерактивного отчёта и проверка гипотезы."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
REPORT = ROOT / "report"


def find_row(rows, **kwargs):
    for row in rows:
        if all(row.get(k) == v for k, v in kwargs.items()):
            return row
    return None


def hypothesis_check(full: dict) -> dict:
    headline = full["headline"]
    ablation = full["ablation"]
    candidates = []
    for method in ("pca_axes", "ica_axes"):
        for size in (256, 384):
            row = find_row(headline, method=method, requested_size=size, length=8, weights="continuous")
            if row is None:
                row = find_row(headline, method=method, size=size, length=8, weights="continuous")
            freq = find_row(headline, method="frequency", requested_size=size, length=8, weights="continuous")
            rnd = find_row(headline, method="random", requested_size=size, length=8, weights="continuous")
            allow = find_row(ablation, method=method, size=size, cognates="allow_cognates")
            block = find_row(ablation, method=method, size=size, cognates="block_cognates")
            if not row or not freq or not rnd or not allow or not block:
                continue
            family_key = "ica_family_axes" if method == "ica_axes" else "pca_family_axes"
            family = full["axis_diagnostics"][family_key]
            n_axes = full["axis_diagnostics"]["n_axes"]
            checks = {
                "expressed_share_ge_050": row["expressed_share"] >= 0.50,
                "beats_frequency": row["expressed_share"] > freq["expressed_share"],
                "beats_random": row["expressed_share"] > rnd["expressed_share"],
                "cognate_block_keeps_half": block["expressed_share"] >= 0.5 * allow["expressed_share"],
                "family_axes_not_majority": family <= n_axes / 2,
            }
            candidates.append(
                {
                    "method": method,
                    "size": size,
                    "length": 8,
                    "weights": "continuous",
                    "expressed_share": row["expressed_share"],
                    "frequency_expressed_share": freq["expressed_share"],
                    "random_expressed_share": rnd["expressed_share"],
                    "cognate_allow": allow["expressed_share"],
                    "cognate_block": block["expressed_share"],
                    "family_axes": family,
                    "checks": checks,
                    "passed": all(checks.values()),
                }
            )
    supported = any(c["passed"] for c in candidates)
    return {
        "supported": supported,
        "criterion": (
            "Гипотеза поддерживается только если для PCA или ICA размера 256 или 384 "
            "при длине 8 и непрерывных весах доля геометрически выраженных отложенных слов "
            "не меньше 0.50, эта доля выше частотного и случайного базиса того же размера, "
            "запрет однокоренных слов сохраняет не меньше половины доли, и не больше половины осей "
            "являются словообразовательными семьями."
        ),
        "candidates": candidates,
        "verdict": (
            "Гипотеза поддержана по заранее заданному критерию."
            if supported
            else "Гипотеза не поддержана по заранее заданному критерию."
        ),
    }


def compact_axes(axes: list[dict]) -> list[dict]:
    out = []
    for a in axes:
        out.append(
            {
                "axis": a["axis"],
                "positive": a["positive"],
                "negative": a["negative"],
                "middle": a["middle"],
                "stem_share": a["stem_share"],
                "pos_purity": a["pos_purity"],
                "kurtosis": a["kurtosis"],
                "variance": a["variance"],
                "pole_median_freq": a["pole_median_freq"],
                "hist": a["hist"],
            }
        )
    return out


def main() -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    pilot = json.loads((RESULTS / "pilot.json").read_text(encoding="utf-8"))
    full = json.loads((RESULTS / "full.json").read_text(encoding="utf-8"))
    notes_path = RESULTS / "interpretability_notes.json"
    notes = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else {}
    verdict = hypothesis_check(full)
    (RESULTS / "hypothesis.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")

    def slim_rows(rows):
        keep = [
            "method",
            "size",
            "requested_size",
            "length",
            "weights",
            "cosine_mean",
            "cosine_median",
            "recall1",
            "recall5",
            "recall10",
            "mrr",
            "median_rank",
            "expressed_share",
            "coding_bits_mean",
            "lexical_bits_mean",
            "definition_len_mean",
            "definition_freq_rank_mean",
            "cognate_definition_share",
            "cognates",
            "n",
            "sample",
        ]
        return [{k: row[k] for k in keep if k in row} for row in rows]

    payload = {
        "meta": full["meta"],
        "pilot_meta": {
            "n_train": pilot["n_train"],
            "n_test": pilot["n_test"],
            "n_vocab": pilot["n_vocab"],
            "grid_sample": pilot["grid_sample"],
            "elapsed_sec": pilot["elapsed_sec"],
            "axis_diagnostics": pilot["axis_diagnostics"],
        },
        "full_meta": {
            "n_train": full["n_train"],
            "n_test": full["n_test"],
            "n_vocab": full["n_vocab"],
            "grid_sample": full["grid_sample"],
            "headline_sample": full["headline_sample"],
            "ablation_sample": full["ablation_sample"],
            "elapsed_sec": full["elapsed_sec"],
            "axis_diagnostics": full["axis_diagnostics"],
            "notes": full["notes"],
        },
        "hypothesis": verdict,
        "interpretability": notes,
        "pca_axes": compact_axes(full["pca_axes"]),
        "ica_axes": compact_axes(full["ica_axes"]),
        "pilot_pca_axes": compact_axes(pilot["pca_axes"]),
        "pilot_ica_axes": compact_axes(pilot["ica_axes"]),
        "bases": full["bases"],
        "pilot_bases": {k: v for k, v in pilot["bases"].items() if k.endswith(":256") or k.endswith(":384")},
        "grid": slim_rows(full["grid"]),
        "headline": slim_rows(full["headline"]),
        "ablation": slim_rows(full["ablation"]),
        "pilot_grid": slim_rows(pilot["grid"]),
        "pilot_headline": slim_rows(pilot["headline"]),
        "pilot_ablation": slim_rows(pilot["ablation"]),
        "random_variance": full["random_variance"],
        "examples": full["examples"],
        "pilot_examples": pilot["examples"],
        "guess_items": full["guess_items"],
    }
    (REPORT / "data.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print("wrote", REPORT / "data.json", "supported", verdict["supported"])
    print(json.dumps(verdict, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
