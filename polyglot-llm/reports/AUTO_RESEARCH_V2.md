# RESEARCH_V2.md — Polyglot v2

Отчёт опирается только на сохранённые измерения v2. Результаты v1 сохранены отдельно и не переписывались.
Симулированных чисел нет. Если эксперимент не запускался, это указано явно.

## 1. Зачем понадобился v2

Аудит v1 зафиксирован в `AUDIT.md`. Главные ограничения: псевдорепликация, повторное решение задачи в E02, узкий E09, n=6 в E11, открытый русский словарь в E13, слабый случайный контроль E18, resume без ключа модели и протокола.

## 2. Модель и оборудование

- Модель: `Qwen/Qwen3-0.6B`
- Revision: `c1899de289a04d12100db370d81485cdf75e47ca`
- Устройство: `cpu`
- CUDA: `False`
- Quantization: `none`
- dtype: `float32`
- CPU fallback: `True`
- Git commit: `fe9e75a54e2f858b644c09554feedeb72cc1a489`

Числа CPU/Qwen3-0.6B нельзя читать как результат Qwen3-4B NF4.

## 3. Данные

Обязательный синтетический бенчмарк: `datasets/v2_synthetic/`.
Естественные выборки: XNLI premises RU/ZH/EN, OPUS-100 для плотности токенизации, Wikipedia ZH для E13.
FLORES-200 в этой среде gated и не использовался.
Синтетика и естественные данные анализируются раздельно. Синтетический E11 использует одну схему SVO; E13 — один шаблон рассказа.

## 4. Статистика

Независимое наблюдение — `semantic_id` / `group_id`. Используются cluster bootstrap, парные сравнения, McNemar где есть бинарные пары, перестановки и заранее зафиксированные пороги из `hypotheses_v2.yaml`.
Smoke/pilot не подтверждают гипотезы. Отсутствие значимости не доказывает отсутствие эффекта.

## 5. Результаты

### E11v2

- Статус: **PARTIALLY_SUPPORTED**
- Выборка: `research`
- Предварительный прогон: `True`
- Метрики: `{"holdout_recall@1_ru_zh": 0.361328125, "holdout_S_l": 0.0003328250721097001, "holdout_S_l_ci": {"mean": 0.0003328250721097001, "low": 0.00031887046061456273, "high": 0.0003460680134594455, "n": 512, "n_clusters": 32, "method": "cluster_bootstrap"}, "chance_recall": 0.001953125, "n_independent_groups": 32}`
- Заметки: Layer chosen on synthetic validation. Holdout confirms. Synthetic SVO groups share template_id; cluster bootstrap uses group_id. Natural XNLI is reported separately. FLORES-200 was gated.

### E09v2

- Статус: **PARTIALLY_SUPPORTED**
- Выборка: `research`
- Предварительный прогон: `True`
- Метрики: `{"cross_lingual_top5_zh": 0.34375, "permutation_baseline": 0.01359375, "effect": 0.33015625}`
- План выборки: `{"suite": "research", "n_requested": 500, "n_actual": 32, "n_available": 507, "reduction_reason": "cpu_budget_cap_32", "device": "cpu", "generative": false, "confirmatory_allowed": false}`
- Заметки: Translation prompts name the target language and are an explicit translation control. Cloze prompts do not name the answer. One-step top-k and teacher forcing are stored separately. CPU reduced permutation count; requested 1000.

### E02v2

- Статус: **INCONCLUSIVE**
- Выборка: `smoke`
- Предварительный прогон: `True`
- Метрики: `{"C": 0.0, "E": 0.0, "effect_C_minus_E": 0.0, "n_independent": 5}`
- План выборки: `{"suite": "smoke", "n_requested": 5, "n_actual": 5, "n_available": 1080, "reduction_reason": null, "device": "cpu", "generative": true, "confirmatory_allowed": false}`
- Заметки: Condition C uses a new prompt with only the generated trace. Gold answers are not placed in metadata given to the model. Requested generation length may be reduced on CPU.

### E08v2

- Статус: **INCONCLUSIVE**
- Выборка: `smoke`
- Предварительный прогон: `True`
- Метрики: `{"release_match": 0.5278943278943279, "control": 0.5076923076923077, "effect": 0.02020202020202022}`
- План выборки: `{"suite": "smoke", "n_requested": 5, "n_actual": 5, "n_available": 720, "reduction_reason": null, "device": "cpu", "generative": true, "confirmatory_allowed": false}`
- Заметки: Release does not apply the mask; counterfactual expected-language probability is recorded. CPU shortened baseline/induction/release and ran ABAB plus reverse control. Additional patterns are implemented in PATTERNS for GPU suites.

### E03v2

- Статус: **INCONCLUSIVE**
- Выборка: `smoke`
- Предварительный прогон: `True`
- Метрики: `{"best": {"lang_a": "RU", "lang_b": "ZH", "block_a": 1, "block_b": 1, "ratio": 1.0, "switch_period": 2, "accuracy": 0.0, "n": 5}, "density_ratio_ru_zh": 1.8624338624338623}`
- План выборки: `{"suite": "smoke", "n_requested": 5, "n_actual": 5, "n_available": 1800, "reduction_reason": null, "device": "cpu", "generative": true, "confirmatory_allowed": false}`
- Заметки: Token ratio and switch frequency are recorded separately. CPU used a reduced schedule grid. Density is measured on parallel train sentences, not on the 10-sentence v1 sample.

### E18v2

- Статус: **INCONCLUSIVE**
- Выборка: `smoke`
- Предварительный прогон: `True`
- Метрики: `{"lang": 0.0, "random_mean": 0.0, "effect": 0.0}`
- План выборки: `{"suite": "smoke", "n_requested": 5, "n_actual": 5, "n_available": 1800, "reduction_reason": null, "device": "cpu", "generative": true, "confirmatory_allowed": false}`
- Заметки: Random masks are size-matched. Frequency balancing uses inverse token length as a proxy and records residual mismatch. 20 partitions are requested; CPU ran fewer and stored both numbers.

### E13v2

- Статус: **INCONCLUSIVE**
- Выборка: `smoke`
- Предварительный прогон: `True`
- Метрики: `{"qa_char_mask": 0.11428571428571428, "leak_total": 0}`
- План выборки: `{"suite": "smoke", "n_requested": 5, "n_actual": 5, "n_available": 256, "reduction_reason": null, "device": "cpu", "generative": true, "confirmatory_allowed": false}`
- Заметки: Answer language is Chinese. Builtin mini lexicon is not an official HSK dump. Soft masks, unknown-rate caps, and full vocab-size grid remain available for GPU. QA is asked in a separate context from the simplified text.

### E19

- Статус: **PARTIALLY_SUPPORTED**
- Выборка: `research`
- Предварительный прогон: `True`
- Метрики: `{"holdout_recall_alpha1": 0.275390625, "random_recall_alpha1": 0.001953125, "effect_vs_random": 0.2734375, "zh_share_plus": 0.0, "zh_share_random": 0.0}`
- План выборки: `{"suite": "research", "n_requested": 500, "n_actual": 32, "n_available": 608, "reduction_reason": "cpu_budget_cap_32", "device": "cpu", "generative": false, "confirmatory_allowed": false}`
- Заметки: Shift estimated on synthetic train only. Holdout geometry uses unseen groups. Causal hook adds the vector to the last position of the chosen layer residual. Weights are not updated. classify_text is a script heuristic.

## 6. Сравнение с v1

v1 и v2 измеряют разные протоколы. Совпадение статуса не означает воспроизведение эффекта.

## 7. Ответы на исследовательские вопросы

Ответы ниже заполняются только если есть соответствующие измерения; иначе вопрос остаётся открытым.

### Формируется ли общее межъязыковое семантическое представление?

Статус `PARTIALLY_SUPPORTED`, preliminary=`True`. Метрики: `{"holdout_recall@1_ru_zh": 0.361328125, "holdout_S_l": 0.0003328250721097001, "holdout_S_l_ci": {"mean": 0.0003328250721097001, "low": 0.00031887046061456273, "high": 0.0003460680134594455, "n": 512, "n_clusters": 32, "method": "cluster_bootstrap"}, "chance_recall": 0.001953125, "n_independent_groups": 32}`.
Интерпретация ограничена моделью, устройством, синтетическим шаблоном и фактическим n.

### Содержит ли распределение логитов информацию о переводах?

Статус `PARTIALLY_SUPPORTED`, preliminary=`True`. Метрики: `{"cross_lingual_top5_zh": 0.34375, "permutation_baseline": 0.01359375, "effect": 0.33015625}`.
Интерпретация ограничена моделью, устройством, синтетическим шаблоном и фактическим n.

### Сохраняется ли рассуждение при принудительном переключении?

Статус `INCONCLUSIVE`, preliminary=`True`. Метрики: `{"C": 0.0, "E": 0.0, "effect_C_minus_E": 0.0, "n_independent": 5}`.
Интерпретация ограничена моделью, устройством, синтетическим шаблоном и фактическим n.

### Усваивает ли модель навязанный паттерн чередования?

Статус `INCONCLUSIVE`, preliminary=`True`. Метрики: `{"release_match": 0.5278943278943279, "control": 0.5076923076923077, "effect": 0.02020202020202022}`.
Интерпретация ограничена моделью, устройством, синтетическим шаблоном и фактическим n.

### Можно ли упрощать китайский ограничением словаря?

Статус `INCONCLUSIVE`, preliminary=`True`. Метрики: `{"qa_char_mask": 0.11428571428571428, "leak_total": 0}`.
Интерпретация ограничена моделью, устройством, синтетическим шаблоном и фактическим n.

### Отделим ли язык от семантики линейным сдвигом? (E19)

Статус `PARTIALLY_SUPPORTED`, preliminary=`True`. Метрики: `{"holdout_recall_alpha1": 0.275390625, "random_recall_alpha1": 0.001953125, "effect_vs_random": 0.2734375, "zh_share_plus": 0.0, "zh_share_random": 0.0}`.
Интерпретация ограничена моделью, устройством, синтетическим шаблоном и фактическим n.

## 8. Ограничения

- Целевая GPU-конфигурация могла быть недоступна.
- Ярлыки языка основаны на письменности.
- CPU уменьшает фактический n и длину генерации; запрошенные значения сохраняются.
- Teacher forcing после первого токена меняет состояние модели.
- Упрощение китайского на одном сюжетном шаблоне не обобщается на HSK и книги.
- Линейный языковой вектор — корреляционный инструмент; каузальный хук проверяет только локальное вмешательство.

## 9. Отрицательные результаты

Отрицательные и inconclusive исходы сохраняются как результаты. Они не заменяются ожидаемыми эффектами.
