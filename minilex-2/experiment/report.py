"""Сборка данных отчёта и проверка заранее заданных гипотез."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
REPORT = ROOT / "report"
CACHE = ROOT / "data" / "cache"
MINILEX1 = ROOT.parent / "minilex-1" / "results"


def find_row(rows, **kwargs):
    for row in rows:
        if all(row.get(k) == v for k, v in kwargs.items()):
            return row
    return None


def control_lookup(summary, name, size, k):
    for item in summary:
        if item["control"] == name and item["size"] == size and item["k"] == k:
            return item
    for item in summary:
        if item["control"] == name and item["k"] == k:
            return item
    return None


def hypothesis_check(full: dict) -> dict:
    selected = full["selected"]
    test = full["selected_test"]
    size = int(selected["requested_size"])
    k = int(selected["k"])
    method = selected["method"]
    cov = control_lookup(full["control_summary"], "real_cov_basis", size, k)
    words = control_lookup(full["control_summary"], "real_random_words", size, k)
    cov_mean = cov["cosine_mean"]["mean"] if cov else None
    cov_half = cov["cosine_mean"].get("half_width", 0.0) if cov else None
    cov_expr = cov["expressed_share"]["mean"] if cov else None
    words_mean = words["cosine_mean"]["mean"] if words else None
    h1_checks = {
        "cosine_beats_cov_control": bool(
            cov_mean is not None and (test["cosine_mean"] - cov_mean) > (cov_half / 2.0)
        ),
        "expressed_beats_cov_control": bool(cov_expr is not None and test["expressed_share"] > cov_expr),
        "cosine_beats_random_words": bool(words_mean is not None and test["cosine_mean"] > words_mean),
    }

    same_k = [
        r
        for r in full["grid"]
        if r["method"] == method and r["split"] == "test" and r["k"] == k and r["activation"] == "continuous"
    ]
    small = [r for r in same_k if r["requested_size"] <= 256]
    large = [r for r in same_k if r["requested_size"] > 300]
    best_small = max(small, key=lambda r: r["cosine_mean"]) if small else None
    best_large = max(large, key=lambda r: r["cosine_mean"]) if large else None
    h2 = bool(best_small and best_large and best_large["cosine_mean"] > best_small["cosine_mean"])
    # bootstrap interval of the difference is approximated by the selected CI only when the
    # compared rows are the selected configuration; otherwise the point comparison is recorded
    # together with the predeclared rule. The support decision uses the point comparison and
    # requires the large-dictionary cosine to exceed the small one.
    h2_detail = {
        "best_small": None if best_small is None else {"size": best_small["requested_size"], "cosine_mean": best_small["cosine_mean"]},
        "best_large": None if best_large is None else {"size": best_large["requested_size"], "cosine_mean": best_large["cosine_mean"]},
    }

    at16 = find_row(full["grid"], method=method, requested_size=size, k=16, split="test", activation="continuous")
    at64 = find_row(full["grid"], method=method, requested_size=size, k=64, split="test", activation="continuous")
    h3 = False
    h3_detail = {}
    if at16 and at64:
        gain = at64["cosine_mean"] - at16["cosine_mean"]
        relative_gap = 1.0 - at16["cosine_mean"]
        h3 = gain < 0.02 or gain < 0.05 * relative_gap
        h3_detail = {"cosine_16": at16["cosine_mean"], "cosine_64": at64["cosine_mean"], "gain": round(gain, 4)}

    curve = sorted(same_k, key=lambda r: r["requested_size"])
    h4 = False
    saturation = None
    if curve:
        best_cos = max(r["cosine_mean"] for r in curve)
        max_size = max(r["requested_size"] for r in curve)
        for row in curve:
            if row["requested_size"] < max_size and abs(best_cos - row["cosine_mean"]) <= 0.01:
                h4 = True
                saturation = row["requested_size"]
                break
        h4_detail = {
            "best_cosine": best_cos,
            "max_size": max_size,
            "saturation_size": saturation,
            "curve": [{"size": r["requested_size"], "cosine_mean": r["cosine_mean"], "expressed_share": r["expressed_share"]} for r in curve],
        }
    else:
        h4_detail = {}

    live = [f for f in full["features"] if not f.get("dead")]
    semantic_ids = {"category", "property", "action", "space_time", "emotion"}
    semantic = [f for f in live if f.get("class_id") in semantic_ids]
    semantic_share = len(semantic) / max(len(live), 1)
    semantic_cognate = float(np.mean([f["cognate_share"] for f in semantic])) if semantic else 1.0
    morph = [f for f in live if f.get("class_id") == "morphology"]
    h5 = semantic_share >= 0.30 and semantic_cognate < 0.40

    stab = full.get("stability") or []
    stab_cos = float(np.mean([s["decoder_cosine_mean"] for s in stab])) if stab else 0.0
    stab_jac = float(np.mean([s["top10_jaccard_mean"] for s in stab])) if stab else 0.0
    h6 = stab_cos >= 0.50 or stab_jac >= 0.20

    lang = full["language"]
    cont_expr = lang["continuous"]["latent"]["expressed_share"]
    bin_expr = lang["binary"]["latent"]["expressed_share"]
    h7 = bin_expr >= 0.70 * cont_expr if cont_expr else False
    rep_expr = lang["continuous"]["representatives"]["expressed_share"]
    rep_cos = lang["continuous"]["representatives"]["cosine_mean"]
    lat_cos = lang["continuous"]["latent"]["cosine_mean"]
    h8 = (rep_expr >= 0.70 * cont_expr if cont_expr else False) or ((lat_cos - rep_cos) < 0.10)

    checks = {
        "H1": {"supported": all(h1_checks.values()), "checks": h1_checks, "selected_cosine": test["cosine_mean"], "cov_control_cosine": cov_mean, "random_words_cosine": words_mean, "selected_expressed": test["expressed_share"], "cov_control_expressed": cov_expr},
        "H2": {"supported": h2, "detail": h2_detail},
        "H3": {"supported": h3, "detail": h3_detail},
        "H4": {"supported": h4, "detail": h4_detail},
        "H5": {"supported": h5, "semantic_share": round(semantic_share, 4), "semantic_cognate_share": round(semantic_cognate, 4), "morphology_share": round(len(morph) / max(len(live), 1), 4), "live": len(live)},
        "H6": {"supported": h6, "decoder_cosine_mean": round(stab_cos, 4), "top10_jaccard_mean": round(stab_jac, 4)},
        "H7": {"supported": h7, "continuous_expressed": cont_expr, "binary_expressed": bin_expr, "ratio": round(bin_expr / cont_expr, 4) if cont_expr else 0.0},
        "H8": {"supported": h8, "representative_expressed": rep_expr, "latent_expressed": cont_expr, "cosine_drop": round(lat_cos - rep_cos, 4)},
        "H9": {"supported": False, "status": "не проверена", "reason": "Человеческое понимание остаётся непроверенным до ответов слепого теста. Автоматические метрики не подтверждают понятность."},
    }
    h0 = checks["H1"]["supported"] and checks["H5"]["supported"] and checks["H7"]["supported"]
    return {
        "H0_supported": h0,
        "verdict": (
            "Основная гипотеза поддержана по заранее заданному критерию."
            if h0
            else "Основная гипотеза не поддержана по заранее заданному критерию."
        ),
        "checks": checks,
        "selected": {"method": method, "size": size, "k": k},
    }


def answers(full: dict, verdict: dict) -> dict:
    checks = verdict["checks"]
    curve = checks["H4"]["detail"].get("curve") or []
    best_size = None
    if curve:
        best_size = max(curve, key=lambda r: r["cosine_mean"])["size"]
    sat = checks["H4"]["detail"].get("saturation_size")
    k = verdict["selected"]["k"]
    cov = checks["H1"]["cov_control_cosine"]
    sel = checks["H1"]["selected_cosine"]
    gap = None if cov is None or sel is None else round(sel - cov, 4)

    q1 = (
        f"На сетке выбранного метода лучший средний косинус на test достигнут при размере словаря {best_size}. "
        + (
            f"Точка насыщения по заранее заданному правилу: {sat}."
            if sat is not None
            else "Точка насыщения по заранее заданному правилу не обнаружена."
        )
        + " Это оценка математической реконструкции, а не числа понятий, понятных человеку."
    )
    q2 = (
        f"Выбранная на validation конфигурация использует до {k} активных признаков на слово. "
        f"При 16 активных признаках средний косинус равен {checks['H3']['detail'].get('cosine_16')}, "
        f"при 64 — {checks['H3']['detail'].get('cosine_64')}. "
        "Число активных признаков описывает длину разреженного кода, а не достаточность смысла для человека."
    )
    q3 = (
        f"Доля живых признаков семантических классов равна {checks['H5']['semantic_share']}, "
        f"доля морфологических признаков равна {checks['H5']['morphology_share']}. "
        f"Гипотеза H5 {'поддержана' if checks['H5']['supported'] else 'не поддержана'}. "
        "Классы получены заранее заданными правилами и не являются человеческой разметкой."
    )
    q4 = (
        f"Средняя близость сопоставленных декодеров равна {checks['H6']['decoder_cosine_mean']}, "
        f"средний Jaccard десяти самых активных слов равен {checks['H6']['top10_jaccard_mean']}. "
        f"Гипотеза устойчивости H6 {'поддержана' if checks['H6']['supported'] else 'не поддержана'}."
    )
    q5 = (
        f"Гипотеза о точке насыщения H4 {'поддержана' if checks['H4']['supported'] else 'не поддержана'}. "
        + (f"Насыщение отмечено начиная с размера {sat}." if sat is not None else "Качество не вышло на плато в пределах посчитанной сетки по заданному порогу 0.01.")
    )
    q6 = (
        f"Средний косинус выбранной конфигурации на test равен {sel}, "
        f"средний косинус контроля с сохранением среднего и ковариации равен {cov}, разность {gap}. "
        f"Гипотеза H1 {'поддержана' if checks['H1']['supported'] else 'не поддержана'}."
    )
    q7 = (
        f"Бинарные активации сохраняют долю выраженных слов {checks['H7']['ratio']} относительно непрерывных. "
        f"Гипотеза H7 {'поддержана' if checks['H7']['supported'] else 'не поддержана'}. "
        "Сохранение геометрического качества не означает сохранение смысла для человека."
    )
    q8 = (
        "Понятность минимального языка человеку не подтверждена автоматическим расчётом. "
        "Слепой тест в отчёте предназначен для этой проверки. "
        f"Переход к реальным словам-представителям меняет средний косинус на {checks['H8']['cosine_drop']}. "
        f"Гипотеза H8 о геометрическом сохранении {'поддержана' if checks['H8']['supported'] else 'не поддержана'}."
    )
    q9 = (
        "Для minilex-3 стоит проверить признаки на независимом корпусе и на человеческой оценке имён, "
        "сравнить униполярные признаки с контекстными представлениями, "
        "измерить устойчивость при другом частотном срезе словаря "
        "и отделить морфологические признаки от семантических более строгой внешней разметкой. "
        "Если случайная геометрия объясняет большую часть реконструкции, следующий эксперимент должен усиливать контроль геометрии, а не только увеличивать словарь."
    )
    return {
        "1": q1,
        "2": q2,
        "3": q3,
        "4": q4,
        "5": q5,
        "6": q6,
        "7": q7,
        "8": q8,
        "9": q9,
        "separation": {
            "reconstruction": "Косинус, ранг, MSE и доля выраженных слов описывают восстановление вектора.",
            "interpretability": "Классы, характерные слова и устойчивость описывают структуру признаков, а не понимание человеком.",
            "human": "Понятность проверяется слепым тестом. До ответов людей вывод о человеческом понимании не делается.",
        },
    }


def slim_feature(feat: dict) -> dict:
    keep = [
        "index", "name", "name_source", "class", "class_id", "top30", "characteristic", "nearest",
        "activation_freq", "activation_mean", "activation_max", "dead", "hist", "pos", "pos_major",
        "pos_purity", "prefix_share", "suffix_share", "cognate_share", "stem_share", "char_jaccard",
        "short_share", "independent_coherence", "x", "y",
    ]
    return {k: feat[k] for k in keep if k in feat}


def minilex1_comparison() -> dict:
    hyp_path = MINILEX1 / "hypothesis.json"
    if not hyp_path.exists():
        return {"available": False}
    hyp = json.loads(hyp_path.read_text(encoding="utf-8"))
    return {
        "available": True,
        "supported": hyp.get("supported"),
        "verdict": hyp.get("verdict"),
        "candidates": hyp.get("candidates"),
        "note": "minilex-1 сравнивал базисы реальных слов. Случайный базис того же размера дал не меньшую геометрическую выразимость, чем базис осей PCA или ICA.",
    }


def write_binary_assets(full: dict) -> None:
    emb = np.load(CACHE / "embeddings.npy")
    words = json.loads((CACHE / "words.json").read_text(encoding="utf-8"))
    # report vocabulary follows decompositions order, which follows the full vocabulary order
    scales = np.max(np.abs(emb), axis=1)
    scales = np.maximum(scales, 1e-8)
    quant = np.clip(np.rint(emb / scales[:, None] * 127.0), -127, 127).astype(np.int8)
    with (REPORT / "embeddings.i8").open("wb") as fh:
        fh.write(struct.pack("<II", quant.shape[0], quant.shape[1]))
        fh.write(scales.astype(np.float32).tobytes())
        fh.write(quant.tobytes())
    model = np.load(RESULTS / "full_primary.npz")
    decoder = model["decoder"].astype(np.float32)
    mean = model["mean"].astype(np.float32)
    with (REPORT / "decoder.f32").open("wb") as fh:
        fh.write(struct.pack("<II", decoder.shape[0], decoder.shape[1]))
        fh.write(mean.tobytes())
        fh.write(decoder.tobytes())
    (REPORT / "words.json").write_text(json.dumps([w["lemma"] for w in words], ensure_ascii=False), encoding="utf-8")


def main() -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / "raw").mkdir(parents=True, exist_ok=True)
    pilot = json.loads((RESULTS / "pilot.json").read_text(encoding="utf-8"))
    full = json.loads((RESULTS / "full.json").read_text(encoding="utf-8"))
    verdict = hypothesis_check(full)
    reply = answers(full, verdict)
    (RESULTS / "hypothesis.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS / "answers.json").write_text(json.dumps(reply, ensure_ascii=False, indent=2), encoding="utf-8")

    def slim_grid(rows):
        keep = [
            "method", "size", "requested_size", "k", "activation", "split", "sample",
            "cosine_mean", "cosine_median", "recall1", "recall5", "recall10", "mrr",
            "median_rank", "expressed_share", "mse", "explained_variance",
            "active_mean", "activation_entropy_mean", "word_bits_mean", "basis_bits",
            "compression_ratio", "index_bits", "dead_share", "activation_freq_mean",
            "duplicate_pair_share", "decoder_norm_mean", "n",
        ]
        return [{k: row[k] for k in keep if k in row} for row in rows]

    payload = {
        "meta": full["meta"],
        "device": full["device"],
        "elapsed_full": full["elapsed_sec"],
        "elapsed_pilot": pilot["elapsed_sec"],
        "selected": full["selected"],
        "selected_test": full["selected_test"],
        "selected_ci": full["selected_ci"],
        "hypothesis": verdict,
        "answers": reply,
        "minilex1": minilex1_comparison(),
        "grid": slim_grid(full["grid"]),
        "pilot_grid": slim_grid(pilot["grid"]),
        "activations": slim_grid(full["activations"]),
        "controls": full["control_summary"],
        "control_rows": [
            {k: row[k] for k in ("control", "seed", "size", "k", "cosine_mean", "cosine_median", "expressed_share", "recall10", "mrr", "mse", "explained_variance") if k in row}
            for row in full["controls"]
        ],
        "diagnostics": full["diagnostics"],
        "stability": full["stability"],
        "features": [slim_feature(f) for f in full["features"]],
        "class_counts": full["class_counts"],
        "embed_method": full["embed_method"],
        "language": full["language"],
        "gallery_good": full["gallery_good"],
        "gallery_bad": full["gallery_bad"],
        "gallery_mid": full["gallery_mid"],
        "guess_items": full["guess_items"],
        "auto_guess_accuracy": full["auto_guess_accuracy"],
        "representatives": full["representatives"],
        "decompositions": full["decompositions"],
        "word2vec": {
            "available": full["word2vec"].get("available"),
            "model": full["word2vec"].get("model"),
            "n_fit": full["word2vec"].get("n_fit"),
            "n_test": full["word2vec"].get("n_test"),
            "n_vocab": full["word2vec"].get("n_vocab"),
            "grid": slim_grid(full["word2vec"].get("grid") or []),
            "control_summary": full["word2vec"].get("control_summary"),
            "elapsed_sec": full["word2vec"].get("elapsed_sec"),
            "note": full["word2vec"].get("note"),
            "reason": full["word2vec"].get("reason"),
        },
        "short_top_features": sum(
            1
            for f in full["features"]
            if f.get("top30") and sum(len(w) <= 3 for w in f["top30"][:10]) / max(len(f["top30"][:10]), 1) >= 0.5
        ),
        "feature_count": len(full["features"]),
        "pilot_selected": pilot["selected"],
        "pilot_selected_test": pilot["selected_test"],
        "llm": full["llm"],
        "notes": full["notes"],
        "n_fit": full["n_fit"],
        "n_validation": full["n_validation"],
        "n_test": full["n_test"],
        "n_vocab": full["n_vocab"],
        "test_eval": full["test_eval"],
        "val_eval": full["val_eval"],
    }
    (REPORT / "data.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    write_binary_assets(full)

    for name in (
        "full_grid.csv",
        "full_controls.csv",
        "full_activations.csv",
        "full_diagnostics.csv",
        "hypothesis.json",
        "answers.json",
        "full_timings.json",
        "llm_responses.json",
        "pilot_grid.csv",
    ):
        src = RESULTS / name
        if src.exists():
            (REPORT / "raw" / name).write_bytes(src.read_bytes())
    print("wrote report data", "H0", verdict["H0_supported"])
    print(json.dumps(verdict, ensure_ascii=False, indent=2)[:4000])


if __name__ == "__main__":
    main()
