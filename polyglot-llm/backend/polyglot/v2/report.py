from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from polyglot.paths import RESULTS, RESULTS_V2, ROOT, ensure_dirs


def collect_v2() -> dict[str, Any]:
    ensure_dirs()
    experiments = {}
    exp_dir = RESULTS_V2 / "experiments"
    if exp_dir.exists():
        for path in sorted(exp_dir.glob("E*.json")):
            experiments[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    provenance = {}
    if (RESULTS_V2 / "provenance.json").exists():
        provenance = json.loads((RESULTS_V2 / "provenance.json").read_text(encoding="utf-8"))
    compare = {}
    if (RESULTS_V2 / "compare_v1_v2.json").exists():
        compare = json.loads((RESULTS_V2 / "compare_v1_v2.json").read_text(encoding="utf-8"))
    return {"experiments": experiments, "provenance": provenance, "compare": compare}


def write_research_v2(payload: dict[str, Any] | None = None) -> Path:
    payload = payload or collect_v2()
    experiments = payload.get("experiments") or {}
    prov = payload.get("provenance") or {}
    lines = [
        "# RESEARCH_V2.md — Polyglot v2",
        "",
        "Отчёт опирается только на сохранённые измерения v2. Результаты v1 сохранены отдельно и не переписывались.",
        "Симулированных чисел нет. Если эксперимент не запускался, это указано явно.",
        "",
        "## 1. Зачем понадобился v2",
        "",
        "Аудит v1 зафиксирован в `AUDIT.md`. Главные ограничения: псевдорепликация, повторное решение задачи в E02, узкий E09, n=6 в E11, открытый русский словарь в E13, слабый случайный контроль E18, resume без ключа модели и протокола.",
        "",
        "## 2. Модель и оборудование",
        "",
        f"- Модель: `{prov.get('model_id', 'не загружалась')}`",
        f"- Revision: `{prov.get('model_revision')}`",
        f"- Устройство: `{prov.get('device')}`",
        f"- CUDA: `{prov.get('cuda')}`",
        f"- Quantization: `{prov.get('quantization')}`",
        f"- dtype: `{prov.get('dtype')}`",
        f"- CPU fallback: `{prov.get('cpu_fallback')}`",
        f"- Git commit: `{prov.get('git_commit')}`",
        "",
        "Числа CPU/Qwen3-0.6B нельзя читать как результат Qwen3-4B NF4.",
        "",
        "## 3. Данные",
        "",
        "Обязательный синтетический бенчмарк: `datasets/v2_synthetic/`.",
        "Естественные выборки: XNLI premises RU/ZH/EN, OPUS-100 для плотности токенизации, Wikipedia ZH для E13.",
        "FLORES-200 в этой среде gated и не использовался.",
        "Синтетика и естественные данные анализируются раздельно. Синтетический E11 использует одну схему SVO; E13 — один шаблон рассказа.",
        "",
        "## 4. Статистика",
        "",
        "Независимое наблюдение — `semantic_id` / `group_id`. Используются cluster bootstrap, парные сравнения, McNemar где есть бинарные пары, перестановки и заранее зафиксированные пороги из `hypotheses_v2.yaml`.",
        "Smoke/pilot не подтверждают гипотезы. Отсутствие значимости не доказывает отсутствие эффекта.",
        "",
        "## 5. Результаты",
        "",
    ]
    order = ["E11v2", "E09v2", "E02v2", "E08v2", "E03v2", "E18v2", "E13v2", "E19"]
    for exp_id in order:
        block = experiments.get(exp_id)
        lines.append(f"### {exp_id}")
        lines.append("")
        if not block:
            lines.append("Статус: NOT_TESTED. Измерений v2 нет.")
            lines.append("")
            continue
        lines.append(f"- Статус: **{block.get('hypothesis_status')}**")
        lines.append(f"- Выборка: `{block.get('suite')}`")
        lines.append(f"- Предварительный прогон: `{block.get('preliminary')}`")
        lines.append(f"- Метрики: `{json.dumps(block.get('metrics'), ensure_ascii=False)}`")
        if block.get("n_plan"):
            lines.append(f"- План выборки: `{json.dumps(block.get('n_plan'), ensure_ascii=False)}`")
        if block.get("notes"):
            lines.append(f"- Заметки: {block['notes']}")
        lines.append("")
    lines += [
        "## 6. Сравнение с v1",
        "",
        "v1 и v2 измеряют разные протоколы. Совпадение статуса не означает воспроизведение эффекта.",
        "",
        "## 7. Ответы на исследовательские вопросы",
        "",
        "Ответы ниже заполняются только если есть соответствующие измерения; иначе вопрос остаётся открытым.",
        "",
    ]
    e11 = experiments.get("E11v2") or {}
    e09 = experiments.get("E09v2") or {}
    e02 = experiments.get("E02v2") or {}
    e08 = experiments.get("E08v2") or {}
    e13 = experiments.get("E13v2") or {}
    e19 = experiments.get("E19") or {}
    qa = [
        ("Формируется ли общее межъязыковое семантическое представление?", e11),
        ("Содержит ли распределение логитов информацию о переводах?", e09),
        ("Сохраняется ли рассуждение при принудительном переключении?", e02),
        ("Усваивает ли модель навязанный паттерн чередования?", e08),
        ("Можно ли упрощать китайский ограничением словаря?", e13),
        ("Отделим ли язык от семантики линейным сдвигом? (E19)", e19),
    ]
    for question, block in qa:
        lines.append(f"### {question}")
        lines.append("")
        if not block:
            lines.append("Недостаточно измерений.")
        else:
            lines.append(
                f"Статус `{block.get('hypothesis_status')}`, preliminary=`{block.get('preliminary')}`. "
                f"Метрики: `{json.dumps(block.get('metrics'), ensure_ascii=False)}`."
            )
            lines.append("Интерпретация ограничена моделью, устройством, синтетическим шаблоном и фактическим n.")
        lines.append("")
    lines += [
        "## 8. Ограничения",
        "",
        "- Целевая GPU-конфигурация могла быть недоступна.",
        "- Ярлыки языка основаны на письменности.",
        "- CPU уменьшает фактический n и длину генерации; запрошенные значения сохраняются.",
        "- Teacher forcing после первого токена меняет состояние модели.",
        "- Упрощение китайского на одном сюжетном шаблоне не обобщается на HSK и книги.",
        "- Линейный языковой вектор — корреляционный инструмент; каузальный хук проверяет только локальное вмешательство.",
        "",
        "## 9. Отрицательные результаты",
        "",
        "Отрицательные и inconclusive исходы сохраняются как результаты. Они не заменяются ожидаемыми эффектами.",
        "",
    ]
    path = ROOT / "reports" / "AUTO_RESEARCH_V2.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    (RESULTS_V2 / "report_payload.json").write_text(json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8")
    return path
