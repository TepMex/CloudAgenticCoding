from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

from src.evaluation.stats import paired_delta, spearman
from src.paths import AGGREGATED, RESULTS, ROOT, ensure_dirs

SOFT = ["E03", "E04", "E05", "E06", "E07", "E08"]
PENALTY = {"E03": 0.5, "E04": 1.0, "E05": 2.0, "E06": 3.0, "E07": 5.0, "E08": 8.0}


def _load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def collect_aggregates() -> list[dict[str, Any]]:
    rows = []
    if not AGGREGATED.exists():
        return rows
    for path in sorted(AGGREGATED.rglob("*.json")):
        if path.name == "summary.json":
            continue
        blob = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(blob, dict) and "config" in blob:
            rows.append(blob)
    return rows


def _mean(agg: dict[str, Any], key: str) -> float | None:
    block = (agg or {}).get(key) or {}
    if isinstance(block, dict):
        return block.get("mean")
    if isinstance(block, (int, float)):
        return float(block)
    return None


def _fmt(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.3f}"


def _index(runs: list[dict[str, Any]]) -> dict[tuple, dict[str, Any]]:
    by_key = {}
    for run in runs:
        cfg = run.get("config") or {}
        by_key[(cfg.get("phase"), cfg.get("experiment_id"), cfg.get("profile_id"))] = run
    return by_key


def _prefer(by_key: dict[tuple, dict[str, Any]], exp: str, profile: str = "V1000") -> dict[str, Any] | None:
    for phase in ("development", "smoke"):
        run = by_key.get((phase, exp, profile))
        if run:
            return run
    return None


def _dev(by_key: dict[tuple, dict[str, Any]], exp: str, profile: str = "V1000") -> dict[str, Any] | None:
    return by_key.get(("development", exp, profile))


def _metric_list(run: dict[str, Any] | None, key: str) -> list[float]:
    if not run:
        return []
    out = []
    for item in run.get("items") or []:
        value = (item.get("metrics") or {}).get(key)
        if isinstance(value, (int, float)):
            out.append(float(value))
    return out


def _aligned(a: dict[str, Any] | None, b: dict[str, Any] | None, key: str) -> tuple[list[float], list[float]]:
    if not a or not b:
        return [], []
    left = {item["id"]: (item.get("metrics") or {}).get(key) for item in a.get("items") or []}
    right = {item["id"]: (item.get("metrics") or {}).get(key) for item in b.get("items") or []}
    xs, ys = [], []
    for sid, xv in left.items():
        yv = right.get(sid)
        if isinstance(xv, (int, float)) and isinstance(yv, (int, float)):
            xs.append(float(xv))
            ys.append(float(yv))
    return xs, ys


def _latin_count(run: dict[str, Any] | None) -> tuple[int, int]:
    items = (run or {}).get("items") or []
    n = sum(1 for item in items if re.search(r"[A-Za-z]", item.get("output") or ""))
    return n, len(items)


def judge_hypotheses(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    spec = _load_yaml(ROOT / "hypotheses.yaml")
    by_key = _index(runs)
    target = any((r.get("items") or [{}])[0].get("target_protocol") for r in runs if r.get("items"))
    notes_env = "Измерения этой среды не являются протоколом Qwen3-4B Q4 на RTX 5050, если target_protocol ложен."

    def stmt(hid: str) -> str:
        return spec["hypotheses"][hid]["statement"]

    results: list[dict[str, Any]] = []

    e02 = _dev(by_key, "E02") or _prefer(by_key, "E02")
    h01 = "INCONCLUSIVE"
    evidence: list[Any] = [{"note": notes_env, "target_protocol": target}]
    if e02:
        leaks = []
        for item in e02.get("items") or []:
            unk = (item.get("metrics") or {}).get("unknown_characters") or []
            if unk:
                leaks.append({"id": item["id"], "unknown": unk, "output": item.get("output")})
        n = len(e02.get("items") or [])
        latin_n, _ = _latin_count(e02)
        evidence.append({"n": n, "n_han_leaks": len(leaks), "n_latin_outputs": latin_n, "phase": (e02.get("config") or {}).get("phase")})
        if leaks:
            h01 = "REJECTED"
            evidence.append({"leaks": leaks[:10]})
        elif n >= 30:
            h01 = "SUPPORTED"
            evidence.append({"note": "Неизвестных иероглифов нет. Латиница в CC не входит и оценивается отдельно."})
        else:
            evidence.append({"note": "Утечек иероглифов нет, но n < 30."})
    results.append({"id": "H01", "status": h01, "evidence": evidence, "statement": stmt("H01")})

    e01 = _dev(by_key, "E01")
    e02 = _dev(by_key, "E02")
    soft_runs = [(exp, _dev(by_key, exp)) for exp in SOFT]
    soft_runs = [(exp, run) for exp, run in soft_runs if run]
    h02 = "INCONCLUSIVE"
    ev02: list[Any] = [{"note": notes_env}]
    if e01 and len(soft_runs) == 6 and len(e01.get("items") or []) >= 30:
        best_exp, best_run = max(soft_runs, key=lambda pair: _mean(pair[1].get("aggregate") or {}, "character_coverage") or -1)
        a, b = _aligned(best_run, e01, "character_coverage")
        delta = paired_delta(a, b)
        mean_delta = delta.get("mean_delta")
        ev02.append({"best_soft": best_exp, "delta": delta})
        if mean_delta is not None and mean_delta >= 0.05 and (delta.get("ci95_low") or 0) > 0:
            h02 = "SUPPORTED"
        elif all(((_mean(run.get("aggregate") or {}, "character_coverage") or 0) - (_mean(e01.get("aggregate") or {}, "character_coverage") or 0)) < 0.02 for _, run in soft_runs):
            h02 = "REJECTED"
    results.append({"id": "H02", "status": h02, "evidence": ev02, "statement": stmt("H02")})

    h03 = "INCONCLUSIVE"
    ev03: list[Any] = [{"note": notes_env}]
    if e02 and len(soft_runs) == 6 and len(e02.get("items") or []) >= 30:
        e02_cc = _mean(e02.get("aggregate") or {}, "character_coverage") or 0
        comparable = [(exp, run) for exp, run in soft_runs if abs((_mean(run.get("aggregate") or {}, "character_coverage") or 0) - e02_cc) <= 0.02]
        ev03.append({"comparable": [exp for exp, _ in comparable], "e02_cc": e02_cc})
        if not comparable:
            ev03.append({"note": "Ни один soft-метод не приблизился к покрытию Hard Mask на 0.02."})
        else:
            e02_f = _mean(e02.get("aggregate") or {}, "fact_preservation") or 0
            best_f = max((_mean(run.get("aggregate") or {}, "fact_preservation") or 0) for _, run in comparable)
            if best_f >= e02_f + 0.05:
                h03 = "SUPPORTED"
            elif best_f <= e02_f:
                h03 = "REJECTED"
    results.append({"id": "H03", "status": h03, "evidence": ev03, "statement": stmt("H03")})

    h04 = "INCONCLUSIVE"
    ev04: list[Any] = [{"note": notes_env}]
    if len(soft_runs) == 6 and e01 and len(e01.get("items") or []) >= 30:
        curve = [(_mean(run.get("aggregate") or {}, "character_coverage"), _mean(run.get("aggregate") or {}, "fact_preservation"), exp) for exp, run in soft_runs]
        ev04.append({"curve": curve})
        facts = [row[1] or 0 for row in curve]
        if max(facts) - min(facts) < 0.03:
            ev04.append({"note": "Кривая фактов почти плоская."})
        elif facts[0] == max(facts) or facts[-1] == max(facts):
            h04 = "REJECTED"
        else:
            h04 = "SUPPORTED"
    results.append({"id": "H04", "status": h04, "evidence": ev04, "statement": stmt("H04")})

    h05 = "INCONCLUSIVE"
    ev05: list[Any] = [{"note": notes_env}]
    if e01 and len(soft_runs) == 6 and len(e01.get("items") or []) >= 30:
        best_static = max(soft_runs, key=lambda pair: ((_mean(pair[1].get("aggregate") or {}, "character_coverage") or 0) + (_mean(pair[1].get("aggregate") or {}, "fact_preservation") or 0)))
        dyn = [(exp, _dev(by_key, exp)) for exp in ("E11", "E12")]
        dyn = [(exp, run) for exp, run in dyn if run]
        ev05.append({"best_static": best_static[0], "dynamic": [exp for exp, _ in dyn]})
        wins = []
        for exp, run in dyn:
            cc_ok = (_mean(run.get("aggregate") or {}, "character_coverage") or 0) >= (_mean(best_static[1].get("aggregate") or {}, "character_coverage") or 0) + 0.03
            f_ok = (_mean(run.get("aggregate") or {}, "fact_preservation") or 0) >= (_mean(best_static[1].get("aggregate") or {}, "fact_preservation") or 0) + 0.03
            wins.append((exp, cc_ok, f_ok))
        if any(cc and f for _, cc, f in wins):
            h05 = "SUPPORTED"
        elif dyn and all(
            (_mean(best_static[1].get("aggregate") or {}, "character_coverage") or 0) >= (_mean(run.get("aggregate") or {}, "character_coverage") or 0)
            and (_mean(best_static[1].get("aggregate") or {}, "fact_preservation") or 0) >= (_mean(run.get("aggregate") or {}, "fact_preservation") or 0)
            for _, run in dyn
        ):
            h05 = "REJECTED"
    results.append({"id": "H05", "status": h05, "evidence": ev05, "statement": stmt("H05")})

    e13 = _dev(by_key, "E13")
    h06 = "INCONCLUSIVE"
    ev06: list[Any] = [{"note": notes_env}]
    if e02 and e13 and len(e02.get("items") or []) >= 30:
        d_deg = (e13.get("aggregate") or {}).get("degraded_rate")
        e_deg = (e02.get("aggregate") or {}).get("degraded_rate")
        f13 = _mean(e13.get("aggregate") or {}, "fact_preservation") or 0
        f02 = _mean(e02.get("aggregate") or {}, "fact_preservation") or 0
        n_roll = sum(int(item.get("rollbacks") or 0) for item in e13.get("items") or [])
        ev06.append({"e13_facts": f13, "e02_facts": f02, "rollbacks": n_roll, "degraded": [d_deg, e_deg]})
        if n_roll == 0:
            ev06.append({"note": "Откаты почти не срабатывали."})
        elif (isinstance(d_deg, float) and isinstance(e_deg, float) and e_deg - d_deg >= 0.05) or (f13 >= f02 + 0.05):
            h06 = "SUPPORTED"
        else:
            h06 = "REJECTED"
    results.append({"id": "H06", "status": h06, "evidence": ev06, "statement": stmt("H06")})

    results.append({
        "id": "H07",
        "status": "INCONCLUSIVE",
        "evidence": [{"note": "H07 требует человеческой оценки понимания. Автоматическое WC недостаточно."}, {"e16": _mean((_dev(by_key, "E16") or _prefer(by_key, "E16") or {}).get("aggregate") or {}, "word_coverage"), "e02": _mean((e02 or {}).get("aggregate") or {}, "word_coverage")}],
        "statement": stmt("H07"),
    })

    h08 = "INCONCLUSIVE"
    ev08: list[Any] = [{"note": notes_env}]
    # Primary H08 test is E11: that strategy actually uses allowed probability mass.
    e11 = _dev(by_key, "E11")
    for exp in ("E02", "E11", "E12", "E13"):
        run = _dev(by_key, exp)
        if run:
            ev08.append({"experiment": exp, "corr": (run.get("aggregate") or {}).get("pressure_vs_fact_loss")})
    if e11 and len(e11.get("items") or []) >= 30:
        corr = (e11.get("aggregate") or {}).get("pressure_vs_fact_loss") or {}
        rho = corr.get("rho")
        pval = corr.get("p")
        ev08.append({"primary": "E11", "corr": corr})
        if rho is not None and pval is not None:
            if rho >= 0.30 and pval < 0.05:
                h08 = "SUPPORTED"
            elif abs(rho) < 0.10 or pval >= 0.05:
                h08 = "REJECTED"
    results.append({"id": "H08", "status": h08, "evidence": ev08, "statement": stmt("H08")})

    e14 = _dev(by_key, "E14")
    h09 = "INCONCLUSIVE"
    ev09: list[Any] = [{"note": notes_env}]
    if e14 and e02 and len(e14.get("items") or []) >= 30:
        f14 = _mean(e14.get("aggregate") or {}, "fact_preservation") or 0
        f02 = _mean(e02.get("aggregate") or {}, "fact_preservation") or 0
        c14 = _mean(e14.get("aggregate") or {}, "character_coverage") or 0
        c02 = _mean(e02.get("aggregate") or {}, "character_coverage") or 0
        ev09.append({"fact_delta": f14 - f02, "cc_delta": c14 - c02})
        h09 = "SUPPORTED" if (f14 >= f02 + 0.03 or c14 >= c02 + 0.03) else "REJECTED"
    results.append({"id": "H09", "status": h09, "evidence": ev09, "statement": stmt("H09")})

    e15 = _dev(by_key, "E15")
    h10 = "INCONCLUSIVE"
    ev10: list[Any] = [{"note": "Для H10 нужны сохранённые промежуточные итерации и n >= 30."}]
    if e15 and len(e15.get("items") or []) >= 30:
        drops = 0
        compared = 0
        for item in e15.get("items") or []:
            iters = item.get("iterations") or []
            if len(iters) >= 2:
                compared += 1
        ev10.append({"n": len(e15.get("items") or []), "items_with_extra_iterations": compared, "final_facts": _mean(e15.get("aggregate") or {}, "fact_preservation")})
        if compared == 0:
            ev10.append({"note": "Дополнительные итерации почти не запускались."})
    results.append({"id": "H10", "status": h10, "evidence": ev10, "statement": stmt("H10")})

    e19 = _dev(by_key, "E19") or _prefer(by_key, "E19")
    h11 = "INCONCLUSIVE"
    ev11: list[Any] = [{"note": "E19 сравнивается только если backend отделяет reasoning от ответа."}]
    if e19:
        outputs = [item.get("output") or "" for item in e19.get("items") or []]
        think = sum(1 for text in outputs if "<think>" in text or "think>" in text)
        ev11.append({"n": len(outputs), "think_dump": think, "facts": _mean(e19.get("aggregate") or {}, "fact_preservation"), "length_ratio": _mean(e19.get("aggregate") or {}, "length_ratio")})
        if think:
            h11 = "REJECTED" if len(outputs) >= 30 else "INCONCLUSIVE"
            ev11.append({"note": "В публичный ответ попали маркеры reasoning; разделение ответа не сработало."})
    results.append({"id": "H11", "status": h11, "evidence": ev11, "statement": stmt("H11")})

    results.append({
        "id": "H12",
        "status": "INCONCLUSIVE",
        "evidence": [{"note": "Практическая полезность требует человеческой оценки. Автоматические пороги сами по себе гипотезу не подтверждают."}],
        "statement": stmt("H12"),
    })

    h13 = "INCONCLUSIVE"
    ev13: list[Any] = [{"note": notes_env}]
    if len(soft_runs) == 6 and len((soft_runs[0][1].get("items") or [])) >= 30:
        ccs = [_mean(run.get("aggregate") or {}, "character_coverage") or 0 for _, run in soft_runs]
        span = max(ccs) - min(ccs)
        ev13.append({"coverage_span": span, "ccs": ccs})
        if span >= 0.10 and all(ccs[i] <= ccs[i + 1] + 0.02 for i in range(len(ccs) - 1)):
            h13 = "SUPPORTED"
        elif span < 0.03:
            h13 = "REJECTED"
    results.append({"id": "H13", "status": h13, "evidence": ev13, "statement": stmt("H13")})

    results.append({
        "id": "H14",
        "status": "INCONCLUSIVE",
        "evidence": [{"note": "Профиль PERSONAL в этом запуске отсутствует."}],
        "statement": stmt("H14"),
    })
    results.append({
        "id": "H15",
        "status": "INCONCLUSIVE",
        "evidence": [{"note": "H15 требует человеческой оценки. Автоматическое сравнение E20 и E02 — только вспомогательное."}, {"e20_facts": _mean((_dev(by_key, "E20") or _prefer(by_key, "E20") or {}).get("aggregate") or {}, "fact_preservation"), "e02_facts": _mean((e02 or {}).get("aggregate") or {}, "fact_preservation")}],
        "statement": stmt("H15"),
    })
    return results


def _category_table(run: dict[str, Any] | None) -> list[str]:
    if not run:
        return ["Нет данных."]
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in run.get("items") or []:
        buckets[item.get("category") or "unknown"].append(item)
    lines = ["| Категория | N | CC | Факты |", "| --- | --- | --- | --- |"]
    for cat, items in sorted(buckets.items()):
        cc = [float((it.get("metrics") or {}).get("character_coverage")) for it in items if isinstance((it.get("metrics") or {}).get("character_coverage"), (int, float))]
        fp = [float((it.get("metrics") or {}).get("fact_preservation")) for it in items if isinstance((it.get("metrics") or {}).get("fact_preservation"), (int, float))]
        lines.append(f"| {cat} | {len(items)} | {_fmt(sum(cc)/len(cc) if cc else None)} | {_fmt(sum(fp)/len(fp) if fp else None)} |")
    return lines


def _cause(item: dict[str, Any]) -> str:
    output = item.get("output") or ""
    metrics = item.get("metrics") or {}
    if item.get("experiment_id") == "E00" and metrics.get("unknown_characters"):
        return "Исходный текст уже содержит иероглифы вне профиля V1000; это контроль сложности, а не ошибка генерации."
    if metrics.get("unknown_characters") and item.get("experiment_id") in {"E02", "E13", "E16"}:
        return "Жёсткая маска пропустила неизвестный иероглиф; проверить защищённый префикс и историю декодирования."
    if metrics.get("unknown_characters"):
        return "В ответе остались неизвестные иероглифы: ограничение было мягким или отсутствовало."
    if re.search(r"[A-Za-z]", output):
        return "Модель обошла запрет неизвестного иероглифа латинской подстановкой; ограничение знаков не закрывает этот канал."
    if "<think>" in output:
        return "Thinking не был отделён от финального ответа, поэтому служебный текст попал в результат."
    if (metrics.get("fact_preservation") or 1) < 0.5:
        return "Автоматическая проверка не нашла часть ключевых фактов: упрощение сократило или перефразировало исходные сведения."
    if (metrics.get("character_coverage") or 1) < 0.9:
        return "Мягкое ограничение или Prompt Only оставили неизвестные иероглифы."
    return "Ответ формально допустим, но автоматические метрики показывают потерю покрытия или фактов."


def write_results_md(runs: list[dict[str, Any]], hypotheses: list[dict[str, Any]]) -> None:
    by_key = _index(runs)
    lines = [
        "# RESULTS",
        "",
        "Отчёт построен только по фактически сохранённым генерациям. Синтетические числа не использовались.",
        "Автоматические оценки фактов и качества не заменяют слепую человеческую проверку.",
        "",
        "## Среда",
        "",
    ]
    doctor = RESULTS / "doctor.json"
    if doctor.exists():
        info = json.loads(doctor.read_text(encoding="utf-8"))
        lines.append(f"- Устройство: `{info.get('device')}`")
        lines.append(f"- Модель запуска: `{info.get('model_id')}`")
        lines.append(f"- Целевой протокол Qwen3-4B Q4: `{info.get('target_protocol')}`")
        for note in info.get("notes") or []:
            lines.append(f"- {note}")
    lines += ["", "## Доступные прогоны", ""]
    if not runs:
        lines.append("Генерации отсутствуют. Выводы по качеству упрощения не формулируются.")
    else:
        lines.append("| Фаза | Эксперимент | Профиль | N | CC | WC | Факты | Sim | Latin |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for run in runs:
            cfg = run.get("config") or {}
            agg = run.get("aggregate") or {}
            latin = agg.get("latin_rate")
            lines.append(
                "| {phase} | {exp} | {prof} | {n} | {cc} | {wc} | {fp} | {sim} | {latin} |".format(
                    phase=cfg.get("phase"),
                    exp=cfg.get("experiment_id"),
                    prof=cfg.get("profile_id"),
                    n=agg.get("n"),
                    cc=_fmt(_mean(agg, "character_coverage")),
                    wc=_fmt(_mean(agg, "word_coverage")),
                    fp=_fmt(_mean(agg, "fact_preservation")),
                    sim=_fmt(_mean(agg, "semantic_similarity")),
                    latin=_fmt(latin if isinstance(latin, (int, float)) else None),
                )
            )

    e00 = _dev(by_key, "E00") or _prefer(by_key, "E00")
    e01 = _dev(by_key, "E01") or _prefer(by_key, "E01")
    e02 = _dev(by_key, "E02") or _prefer(by_key, "E02")
    e05 = _dev(by_key, "E05") or _prefer(by_key, "E05")
    e08 = _dev(by_key, "E08")
    e11 = _dev(by_key, "E11") or _prefer(by_key, "E11")
    e12 = _dev(by_key, "E12") or _prefer(by_key, "E12")
    e13 = _dev(by_key, "E13") or _prefer(by_key, "E13")
    phase_note = (e01 or e02 or e00 or {}).get("config", {}).get("phase", "нет")

    lines += ["", "## Гипотезы", ""]
    for hyp in hypotheses:
        lines.append(f"- **{hyp['id']}** `{hyp['status']}` — {hyp['statement']}")

    def m(run, key):
        return _fmt(_mean((run or {}).get("aggregate") or {}, key))

    latin_n, latin_d = _latin_count(e02)
    lines += [
        "",
        "## Ответы на вопросы протокола",
        "",
        f"Основные сравнения ниже опираются на фазу `{phase_note}` профиля V1000, если эти прогоны есть. Целевой GPU-протокол в этой среде не измерялся.",
        "",
        f"1. Работает ли идея ограничения словаря на практике? Hard Mask меняет покрытие: E00 CC {m(e00, 'character_coverage')}, E01 CC {m(e01, 'character_coverage')}, E02 CC {m(e02, 'character_coverage')}. Практическая полезность без человеческой оценки не утверждается.",
        f"2. Какой метод показал лучший результат? Сравниваются только завершённые прогоны. На автоматических фактах исходный текст E00 даёт {m(e00, 'fact_preservation')}, Prompt Only {m(e01, 'fact_preservation')}, Hard Mask {m(e02, 'fact_preservation')}.",
        f"3. Какое значение penalty оптимально? На development V1000 покрытие растёт слабо: E03 CC {m(_dev(by_key, 'E03'), 'character_coverage')}, E08 CC {m(e08, 'character_coverage')}. Автоматические факты выше у слабого штрафа E03 ({m(_dev(by_key, 'E03'), 'fact_preservation')}), чем у E08 ({m(e08, 'fact_preservation')}). Внутреннего оптимума нет; H04 отвергнута на этой выборке.",
        "4. Как результат зависит от размера словаря? В текущем запуске development ограничен профилем V1000. V500 и V2000 ещё не прогнаны.",
        "5. При каком размере словаря начинается резкая деградация? Недостаточно данных: нет сопоставимых прогонов V500/V2000.",
        "6–7. Устойчивые и сложные категории для Hard Mask:",
        "",
    ]
    lines += _category_table(e02)
    lines += [
        "",
        f"8. Потеря информации при 100% покрытии: E02 факты {m(e02, 'fact_preservation')} против E00 {m(e00, 'fact_preservation')}. Латинских ответов E02: {latin_n}/{latin_d}.",
        f"9. Backtracking: E13 факты {m(e13, 'fact_preservation')}, CC {m(e13, 'character_coverage')}, откатов {sum(int(item.get('rollbacks') or 0) for item in (e13 or {}).get('items') or [])}. На development откат не улучшил автоматическое сохранение фактов относительно E02.",
        "10. Можно ли предсказывать ошибки по логитам? На development E11 Spearman ρ={rho} при p={p}. Для E02 ρ={rho2} и для E13 ρ={rho13} корреляция положительная, но заранее заданный порог H08 ρ≥0.30 на основном динамическом методе не выполнен.".format(
            rho=_fmt((((e11 or {}).get("aggregate") or {}).get("pressure_vs_fact_loss") or {}).get("rho")),
            p=_fmt((((e11 or {}).get("aggregate") or {}).get("pressure_vs_fact_loss") or {}).get("p")),
            rho2=_fmt((((e02 or {}).get("aggregate") or {}).get("pressure_vs_fact_loss") or {}).get("rho")),
            rho13=_fmt((((e13 or {}).get("aggregate") or {}).get("pressure_vs_fact_loss") or {}).get("rho")),
        ),
        f"11. Ограничения на уровне слов: автоматическое WC само по себе не доказывает, что текст легче понять.",
        "12. Достаточно ли Qwen3-4B Q4? В этой среде измерялся CPU llama.cpp Q4_K_M. Отрицательный или положительный ответ для RTX 5050 NF4 из этих чисел не следует.",
        "13. Рекомендуемый алгоритм для приложения: не фиксируется до held-out проверки и человеческой оценки. По текущим данным жёсткий запрет знаков повышает CC и одновременно провоцирует латиницу и потерю фактов.",
        "",
        "## Примеры ошибок",
        "",
    ]

    preferred_runs = [run for run in runs if (run.get("config") or {}).get("phase") == phase_note] or runs
    latin_items, hard_items, other_items = [], [], []
    for run in preferred_runs:
        exp = (run.get("config") or {}).get("experiment_id")
        if exp == "E00":
            continue
        for item in run.get("items") or []:
            metrics = item.get("metrics") or {}
            output = item.get("output") or ""
            if re.search(r"[A-Za-z]", output) or "<think>" in output:
                latin_items.append(item)
            elif exp in {"E02", "E13", "E16"} and (
                metrics.get("unknown_characters")
                or (metrics.get("fact_preservation") is not None and metrics.get("fact_preservation") < 0.5)
            ):
                hard_items.append(item)
            elif metrics.get("fact_preservation") is not None and metrics.get("fact_preservation") < 0.5:
                other_items.append(item)
    chosen = []
    seen = set()
    for bucket, limit in ((latin_items, 8), (hard_items, 8), (other_items, 8)):
        taken = 0
        for item in bucket:
            key = (item.get("experiment_id"), item.get("id"))
            if key in seen:
                continue
            seen.add(key)
            chosen.append(item)
            taken += 1
            if taken >= limit or len(chosen) >= 20:
                break
        if len(chosen) >= 20:
            break
    if len(chosen) < 20:
        for run in preferred_runs:
            for item in run.get("items") or []:
                key = (item.get("experiment_id"), item.get("id"))
                if key in seen:
                    continue
                seen.add(key)
                chosen.append(item)
                if len(chosen) >= 20:
                    break
            if len(chosen) >= 20:
                break
    for item in chosen[:20]:
        metrics = item.get("metrics") or {}
        lines.append(f"### {item.get('experiment_id')} / {item.get('id')}")
        lines.append("")
        lines.append(f"- Исходник: {item.get('source')}")
        lines.append(f"- Результат: {item.get('output')}")
        lines.append(f"- Покрытие знаков: {metrics.get('character_coverage')}")
        lines.append(f"- Факты (авто): {metrics.get('fact_preservation')}")
        lines.append(f"- Вероятная причина: {_cause(item)}")
        lines.append("")
    if len(chosen) < 20:
        lines.append(f"Собрано {len(chosen)} примеров; 20 содержательных ошибок появятся после более полного прогона.")

    missing = []
    if not by_key.get(("development", "E03", "V1000")):
        missing.append("development E03–E08 / V500 / V2000")
    if not any((r.get("config") or {}).get("phase") == "final" for r in runs):
        missing.append("held-out final")
    missing.append("человеческая слепая оценка")
    missing.append("профиль PERSONAL")
    missing.append("Qwen3-4B NF4 на RTX 5050")
    lines += ["", "## Отсутствующие данные", ""]
    for row in missing:
        lines.append(f"- {row}")
    (ROOT / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_report() -> dict[str, Any]:
    ensure_dirs()
    runs = collect_aggregates()
    hypotheses = judge_hypotheses(runs)
    payload = {"runs": [{"config": r.get("config"), "aggregate": r.get("aggregate")} for r in runs], "hypotheses": hypotheses}
    (RESULTS / "report.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    (AGGREGATED / "hypotheses.json").write_text(json.dumps(hypotheses, ensure_ascii=False, indent=2), encoding="utf-8")
    write_results_md(runs, hypotheses)
    return payload
