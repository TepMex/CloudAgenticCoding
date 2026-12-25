from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from polyglot.paths import REPORTS, RESULTS, ROOT, ensure_dirs
from polyglot.storage.db import Store


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def collect_results() -> dict[str, Any]:
    ensure_dirs()
    store = Store()
    runs = store.list_runs()
    experiments = {}
    exp_dir = RESULTS / "experiments"
    if exp_dir.exists():
        for path in sorted(exp_dir.glob("E*.json")):
            experiments[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    tokenizer_stats = {}
    tok_dir = RESULTS / "tokenizer"
    if tok_dir.exists():
        stats_files = list(tok_dir.glob("*.stats.json"))
        if stats_files:
            tokenizer_stats = json.loads(stats_files[0].read_text(encoding="utf-8"))
    hypotheses = yaml.safe_load((ROOT / "hypotheses.yaml").read_text(encoding="utf-8"))
    doctor = _load_json(RESULTS / "doctor.json", {})
    v2_experiments = {}
    v2_dir = RESULTS / "v2" / "experiments"
    if v2_dir.exists():
        for path in sorted(v2_dir.glob("E*.json")):
            v2_experiments[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    hypotheses_v2 = {}
    hyp2 = ROOT / "hypotheses_v2.yaml"
    if hyp2.exists():
        hypotheses_v2 = yaml.safe_load(hyp2.read_text(encoding="utf-8"))
    compare = _load_json(RESULTS / "v2" / "compare_v1_v2.json", {})
    provenance_v2 = _load_json(RESULTS / "v2" / "provenance.json", {})
    return {
        "doctor": doctor,
        "tokenizer": tokenizer_stats,
        "runs": runs,
        "experiments": experiments,
        "hypotheses": hypotheses,
        "experiments_v2": v2_experiments,
        "hypotheses_v2": hypotheses_v2,
        "compare_v1_v2": compare,
        "provenance_v2": provenance_v2,
        "vocab_browser": _load_json(RESULTS / "tokenizer" / "vocab_sample.json", [])
        or _load_json(RESULTS / "tokenizer" / "vocab_browser.json", [])[:4000],
    }


def write_research_markdown(payload: dict[str, Any] | None = None) -> Path:
    payload = payload or collect_results()
    ensure_dirs()
    doctor = payload.get("doctor") or {}
    tok = payload.get("tokenizer") or {}
    experiments = payload.get("experiments") or {}
    lines = [
        "# RESEARCH.md — polyglot-llm",
        "",
        "Отчёт построен только по фактически сохранённым измерениям. Если эксперимент не запускался, это указано явно.",
        "",
        "## 1. Исходные гипотезы",
        "",
        "Критерии зафиксированы в `hypotheses.yaml` до основных запусков. Ярлыки RU/ZH/EN приближают язык по письменности.",
        "",
        "## 2. Модель и оборудование",
        "",
        f"- Запрошенная целевая модель: `{doctor.get('target_model', 'Qwen/Qwen3-4B')}`",
        f"- Фактически использованная модель: `{doctor.get('model_id', 'не загружалась')}`",
        f"- Устройство: `{doctor.get('device', 'unknown')}`",
        f"- CUDA: `{doctor.get('cuda', False)}`",
        f"- Квантизация NF4: `{doctor.get('quantized', False)}`",
        f"- dtype: `{doctor.get('dtype', 'n/a')}`",
        f"- Замечания: {'; '.join(doctor.get('notes') or ['нет'])}",
        "",
        "## 3. Методология",
        "",
        "Собственный цикл авторегрессии с KV-cache. Hard/soft маски применяются до top-k/top-p.",
        "Полные логиты каждого шага не сохраняются. Для однозначных задач используется двухфазная схема: рассуждение с ограничением, затем короткий ответ без языковой маски.",
        "Основной режим Qwen3: `enable_thinking=False`, кроме E16.",
        "",
        "## 4. Токенизатор",
        "",
    ]
    if tok:
        lines.append(f"- Число токенов: {tok.get('n_tokens')}")
        lines.append(f"- Среднее число символов на токен: {tok.get('mean_chars_per_token')}")
        lines.append(f"- Доля односимвольных токенов: {tok.get('single_char_share')}")
        lines.append(f"- Категории: `{json.dumps(tok.get('category_counts', {}), ensure_ascii=False)}`")
        lines.append(f"- Ограничение ярлыков: {tok.get('script_label_limitation')}")
        lines.append(f"- Покрытие целых слов: `{json.dumps(tok.get('whole_word_coverage', {}), ensure_ascii=False)}`")
        lines.append(f"- Токенов на предложение: `{json.dumps(tok.get('tokens_per_sentence', {}), ensure_ascii=False)}`")
    else:
        lines.append("Анализ токенизатора ещё не сохранён.")
    lines += ["", "## 5. Результаты экспериментов", ""]
    statuses = {}
    for exp_id in [f"E{i:02d}" for i in range(19)]:
        block = experiments.get(exp_id)
        lines.append(f"### {exp_id}")
        lines.append("")
        if not block:
            lines.append("Статус: NOT_TESTED. Эксперимент не запускался в этой среде.")
            lines.append("")
            statuses[exp_id] = "NOT_TESTED"
            continue
        statuses[exp_id] = block.get("hypothesis_status", "INCONCLUSIVE")
        lines.append(f"- Статус гипотезы: **{statuses[exp_id]}**")
        lines.append(f"- Модель: `{block.get('model_id')}`")
        lines.append(f"- Выборка: `{block.get('suite')}`")
        lines.append(f"- Условия: {', '.join(block.get('conditions') or [])}")
        metrics = block.get("metrics") or {}
        lines.append(f"- Метрики: `{json.dumps(metrics, ensure_ascii=False)}`")
        if block.get("notes"):
            lines.append(f"- Заметки: {block['notes']}")
        examples = block.get("examples") or []
        if examples:
            lines.append("- Примеры:")
            for ex in examples[:6]:
                preview = (ex.get("text") or "").replace("\n", " ")[:280]
                lines.append(f"  - `{ex.get('condition')}` / item {ex.get('sample_id')}: {preview}")
        lines.append("")
        inter = REPORTS / f"{exp_id}.md"
        inter.write_text("\n".join(lines[-20:]), encoding="utf-8")

    lines += [
        "## 6. Графики и таблицы",
        "",
        "Интерактивные графики доступны в веб-отчёте. Числовые таблицы сохранены в `results/experiments/*.json`.",
        "",
        "## 7. Примеры сгенерированных текстов",
        "",
        "Примеры приведены в разделах экспериментов и в JSON-артефактах. Это реальные выводы модели, не шаблоны.",
        "",
        "## 8. Статистический анализ",
        "",
        "Для сравнений используются одинаковые задания, bootstrap 95% CI и тест Мак-Немара, когда есть парные бинарные исходы. При малом n статус гипотезы не повышается до SUPPORTED.",
        "",
        "## 9. Неожиданные наблюдения",
        "",
        payload.get("unexpected") or "См. промежуточные отчёты экспериментов.",
        "",
        "## 10. Ограничения",
        "",
        "- Целевая конфигурация Qwen3-4B 4-bit на RTX 5050 в этой среде могла быть недоступна.",
        "- Ярлыки RU/ZH/EN основаны на письменности.",
        "- Морфологический анализ смешанного текста ненадёжен.",
        "- Малый CPU-бюджет сокращает число условий и длину генерации.",
        "- Текстовое рассуждение не раскрывает внутренние вычисления модели.",
        "",
        "## 11. Статус гипотез",
        "",
    ]
    for exp_id, status in statuses.items():
        lines.append(f"- {exp_id}: {status}")
    lines += [
        "",
        "## 12. Альтернативные объяснения",
        "",
        "Деградация может следовать из сокращения пространства токенов, а не из языка. Для этого нужен E18.",
        "Рост compliance может быть следствием маски, а не адаптации.",
        "Высокий cosine similarity скрытых состояний не доказывает универсальный внутренний язык.",
        "",
        "## 13. Следующие эксперименты",
        "",
        "- Повторить приоритетные E09, E08, E11, E12, E13 и контроль E18 на Qwen3-4B 4-bit.",
        "- Увеличить n до screening/full на GPU.",
        "- Добавить человеческую оценку смешанных текстов.",
        "",
        "## 14. Практическая применимость для изучения языков",
        "",
        "E13 проверяет генерацию при ограниченном китайском словаре. Прикладной вывод допустим только после измерений на целевой модели.",
        "",
        "## Ответы на вопросы протокола",
        "",
    ]
    answers = payload.get("protocol_answers") or {}
    questions = [
        "Может ли модель сохранить способность решать задачи при переключении языка каждого токена?",
        "Какова минимальная комфортная длина языкового блока?",
        "Адаптируется ли модель к языковому расписанию?",
        "Продолжает ли она соблюдать расписание после снятия ограничений?",
        "Насколько семантически согласованы альтернативные токены разных языков?",
        "На каких слоях наблюдается максимальная межъязыковая согласованность?",
        "Возникает ли устойчивый смешанный язык?",
        "Можно ли использовать механизм для адаптивного чтения иностранных текстов?",
        "Какие результаты поддерживают гипотезу об общем межъязыковом представлении знаний?",
        "Какие результаты противоречат ей?",
    ]
    for q in questions:
        lines.append(f"### {q}")
        lines.append("")
        lines.append(answers.get(q, "Недостаточно измерений для ответа; см. статусы гипотез."))
        lines.append("")
    path = REPORTS / "AUTO_RESEARCH.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    (RESULTS / "report_payload.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path
