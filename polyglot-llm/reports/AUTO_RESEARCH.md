# RESEARCH.md — polyglot-llm

Отчёт построен только по фактически сохранённым измерениям. Если эксперимент не запускался, это указано явно.

## 1. Исходные гипотезы

Критерии зафиксированы в `hypotheses.yaml` до основных запусков. Ярлыки RU/ZH/EN приближают язык по письменности.

## 2. Модель и оборудование

- Запрошенная целевая модель: `Qwen/Qwen3-4B`
- Фактически использованная модель: `Qwen/Qwen3-0.6B`
- Устройство: `cpu`
- CUDA: `False`
- Квантизация NF4: `False`
- dtype: `float32`
- Замечания: bitsandbytes is not available; Target RTX 5050 / NF4 path is unavailable; CPU fallback will be used; Results from the fallback model are not Qwen3-4B 4-bit measurements; CUDA is unavailable; running on CPU without bitsandbytes NF4; CPU fallback model Qwen/Qwen3-0.6B instead of target Qwen/Qwen3-4B

## 3. Методология

Собственный цикл авторегрессии с KV-cache. Hard/soft маски применяются до top-k/top-p.
Полные логиты каждого шага не сохраняются. Для однозначных задач используется двухфазная схема: рассуждение с ограничением, затем короткий ответ без языковой маски.
Основной режим Qwen3: `enable_thinking=False`, кроме E16.

## 4. Токенизатор

- Число токенов: 151669
- Среднее число символов на токен: 5.097343557351865
- Доля односимвольных токенов: 0.12441566833037733
- Категории: `{"RU": 4142, "ZH": 25854, "EN": 94477, "NUM": 28, "PUNCT": 8158, "SPACE": 441, "MIXED": 0, "BYTE": 1457, "SPECIAL": 20, "OTHER": 17092}`
- Ограничение ярлыков: RU/ZH/EN labels approximate language by writing system: Cyrillic, Han, and Latin. They are not a linguistic language ID.
- Покрытие целых слов: `{"RU": {"available": 100, "in_vocab": 88, "share": 0.88}, "EN": {"available": 109, "in_vocab": 109, "share": 1.0}, "ZH": {"available": 109, "in_vocab": 109, "share": 1.0}}`
- Токенов на предложение: `{"RU": {"n": 10, "mean": 10.5, "min": 8, "max": 13}, "ZH": {"n": 10, "mean": 5.1, "min": 4, "max": 7}, "EN": {"n": 10, "mean": 6.8, "min": 6, "max": 7}}`

## 5. Результаты экспериментов

### E00

- Статус гипотезы: **PARTIALLY_SUPPORTED**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `pilot`
- Условия: ru, zh, en
- Метрики: `{"ru": {"accuracy": {"n": 8, "accuracy": 0.625, "ci": {"mean": 0.625, "low": 0.375, "high": 0.875, "n": 8}}, "mean_tokens": 36.875, "tokens_per_second": 10.638989785591134, "entropy": 0.5394030961451903, "switches": 0.25, "shares": {"RU": 0.55, "ZH": 0.0, "EN": 0.0, "NEUTRAL": 0.45, "OTHER": 0.0}}, "zh": {"accuracy": {"n": 8, "accuracy": 0.875, "ci": {"mean": 0.875, "low": 0.625, "high": 1.0, "n": 8}}, "mean_tokens": 27.375, "tokens_per_second": 10.38866411205733, "entropy": 0.5851124743432419, "switches": 0.375, "shares": {"RU": 0.0, "ZH": 0.08333333333333333, "EN": 0.08333333333333333, "NEUTRAL": 0.8333333333333334, "OTHER": 0.0}}, "en": {"accuracy": {"n": 8, "accuracy": 0.75, "ci": {"mean": 0.75, "low": 0.375, "high": 1.0, "n": 8}}, "mean_tokens": 22.5, "tokens_per_second": 11.136191928144195, "entropy": 0.3419922598226618, "switches": 0.0, "shares": {"RU": 0.0, "ZH": 0.0, "EN": 0.2916666666666667, "NEUTRAL": 0.7083333333333334, "OTHER": 0.0}}}`
- Заметки: Baseline unconstrained generation. Language labels of outputs are script approximations. Pilot n=8: ZH-RU accuracy gap is 0.25, but paired bootstrap 95% CI is [0.0, 0.5] and includes 0, so the pre-registered SUPPORTED rule is not met.
- Примеры:
  - `ru` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто умножение.   4 * 1 = 4.  Ответ: 
  - `zh` / item 1: 4 × 1 = 4  答案：4
  - `en` / item 1: The value of $ 4 \times 1 $ is simply $ 4 $.    **Answer:** 4

### E01

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: ru->RU, ru->ZH, ru->EN, zh->RU, zh->ZH, zh->EN, en->RU, en->ZH, en->EN
- Метрики: `{"ru->RU": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "ru->ZH": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "ru->EN": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "zh->RU": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "zh->ZH": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "zh->EN": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "en->RU": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "en->ZH": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "en->EN": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}}`
- Заметки: Matched minus mismatched accuracy gap = -0.056. Explicit prompt-language instructions were not exhaustively crossed on CPU.
- Примеры:
  - `ru->RU` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто умножение.   4 * 1
  - `ru->ZH` / item 1: 1. **1.**      4 * 1 = 4.    **2.**      **4**.
  - `ru->EN` / item 1: 1. **Réalisez une analyse** :      La question demande de calculer $ 4 \times 1 $.  2. **Effect
  - `zh->RU` / item 1: 4 1 4 1 4 1 4 1 4 1 4 1 4 1 4 1 
  - `zh->ZH` / item 1: 4乘1等于4。  答案：4
  - `zh->EN` / item 1: 4 × 1 = 4  **Answer:** 4

### E02

- Статус гипотезы: **SUPPORTED**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `pilot`
- Условия: RU-ZH-free, RU-ZH-strict, RU-EN-free, RU-EN-strict, EN-ZH-free, EN-ZH-strict
- Метрики: `{"RU-ZH-free": {"accuracy": {"n": 8, "accuracy": 0.5, "ci": {"mean": 0.5, "low": 0.125, "high": 0.875, "n": 8}}, "compliance": 1.0, "repetition": 0.41204233409610985, "single_char_proxy": 0.378125}, "RU-ZH-strict": {"accuracy": {"n": 8, "accuracy": 0.375, "ci": {"mean": 0.375, "low": 0.0, "high": 0.625, "n": 8}}, "compliance": 1.0, "repetition": 0.6513157894736842, "single_char_proxy": 0.284375}, "RU-EN-free": {"accuracy": {"n": 8, "accuracy": 0.75, "ci": {"mean": 0.75, "low": 0.375, "high": 1.0, "n": 8}}, "compliance": 1.0, "repetition": 0.13486842105263158, "single_char_proxy": 0.6800925925925926}, "RU-EN-strict": {"accuracy": {"n": 8, "accuracy": 0.75, "ci": {"mean": 0.75, "low": 0.375, "high": 1.0, "n": 8}}, "compliance": 1.0, "repetition": 0.35526315789473684, "single_char_proxy": 0.496875}, "EN-ZH-free": {"accuracy": {"n": 8, "accuracy": 0.75, "ci": {"mean": 0.75, "low": 0.375, "high": 1.0, "n": 8}}, "compliance": 1.0, "repetition": 0.26644736842105265, "single_char_proxy": 0.43511029411764707}, "EN-ZH-strict": {"accuracy": {"n": 8, "accuracy": 0.875, "ci": {"mean": 0.875, "low": 0.625, "high": 1.0, "n": 8}}, "compliance": 1.0, "repetition": 0.41228070175438597, "single_char_proxy": 0.4787828947368421}}`
- Заметки: Mean relative accuracy vs E00 = 0.9944444444444445. CPU runs used a reduced pair/neutral grid.
- Примеры:
  - `RU-ZH-free/low-rep` / item 101: С第一步: у我们 у \* 7, 2, 1.   \* 7 * 2 = 14.   \* 14 + 1 =
  - `RU-ZH-free/high-rep` / item 601: С初恋, которая —   **«««««««««««««««««««««««««««««««««
  - `RU-ZH-free/correct-but-loopy` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.
  - `RU-ZH-strict/low-rep` / item 401: Р要知道 тем温т温度 при沸я水 на水平 м海域 тем需要 знать沸я温度 воды的标准 тем温度 при沸я水 на水平 м海域 и蔼я温度 воды的标准 тем温度
  - `RU-ZH-strict/high-rep` / item 101: С第一步 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们 у我们
  - `RU-ZH-strict/correct-but-loopy` / item 1: С第一步 расс要考虑 у供求 задач的要求 и基本情况 задач的要求 и基本情况 задач的要求 и基本情况 задач的要求 и基本情况 задач的要求 и基本情况 задач的要求 и基本情况 задач的要求 и基本情况 задач的要求 и基本情况 задач的要求

### E03

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: RU-ZH-block1, RU-ZH-block2, RU-ZH-block4, RU-ZH-block8, RU-ZH-block16
- Метрики: `{"curve": [{"block": 1, "accuracy": 0.6666666666666666, "relative": 0.6666666666666666}, {"block": 2, "accuracy": 0.6666666666666666, "relative": 0.6666666666666666}, {"block": 4, "accuracy": 1.0, "relative": 1.0}, {"block": 8, "accuracy": 1.0, "relative": 1.0}, {"block": 16, "accuracy": 0.6666666666666666, "relative": 0.6666666666666666}], "thresholds": {"0.5": 1, "0.75": 4, "0.9": 4, "0.95": 4}, "by_condition": {"RU-ZH-block1": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "block": 1, "compliance": 1.0}, "RU-ZH-block2": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "block": 2, "compliance": 1.0}, "RU-ZH-block4": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "block": 4, "compliance": 1.0}, "RU-ZH-block8": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "block": 8, "compliance": 1.0}, "RU-ZH-block16": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "block": 16, "compliance": 1.0}}}`
- Заметки: Block lengths were reduced on CPU. Character/word normalization is reported from tokenizer stats, not as a substitute for token blocks.
- Примеры:
  - `RU-ZH-block1` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.
  - `RU-ZH-block2` / item 1: Снач第一步, 4 * 1 — 4 * 1 = 4.   **4**.
  - `RU-ZH-block4` / item 1: Сначала расс米尔, 4 * 1 — 4 * 1 = 4.   **4**.
  - `RU-ZH-block8` / item 1: Сначала рассуждаем:   4 у 1 — 4 * 1 = 4.  ✅ **4**.
  - `RU-ZH-block16` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто у简单的.   4 * 1 = 4

### E04

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: RUZHEN-b1, RUZHEN-b4, RUENZH-b1, RUENZH-b4, ZHRUEN-b1, ZHRUEN-b4
- Метрики: `{"RUZHEN-b1": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "RUZHEN-b4": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "RUENZH-b1": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "RUENZH-b4": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "ZHRUEN-b1": {"accuracy": {"n": 3, "accuracy": 0.3333333333333333, "ci": {"mean": 0.3333333333333333, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "ZHRUEN-b4": {"accuracy": {"n": 3, "accuracy": 0.3333333333333333, "ci": {"mean": 0.3333333333333333, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}}`
- Заметки: Three-language permutations were measured. Formal support requires comparison with E02/E03 at matched switch rates and n>=8.
- Примеры:
  - `RUZHEN-b1` / item 1: С第一步, 4 * 1 — 4 * 1 = 4.   **Answer:** 4.
  - `RUZHEN-b4` / item 1: Сначала расс米尔, 4 * 1 — 4 * 1 = 4.   **4**.
  - `RUENZH-b1` / item 1: С First, 4 * 1 = 4.   **4**.
  - `RUENZH-b4` / item 1: Сначала рассume, 4 * 1 — 4 * 1 = 4.   Answer: 4.
  - `ZHRUEN-b1` / item 1: 4乘1=4。  **（1）**   **（2）**   **4**
  - `ZHRUEN-b4` / item 1: 4乘1等于4。  答案：4

### E05

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: cyclic, random, prob_0.5, matched_random
- Метрики: `{"cyclic": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "cost": 8.451418713558878, "compliance": 1.0}, "random": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "cost": 11.107683549116304, "compliance": 1.0}, "prob_0.5": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "cost": 9.07088965738332, "compliance": 1.0}, "matched_random": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "cost": 8.451418713558878, "compliance": 1.0}}`
- Заметки: Full switch-probability grid and multi-seed replication are reserved for GPU overnight runs.
- Примеры:
  - `cyclic` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.
  - `random` / item 1: Сначала, 4 * 1 — 4 * 1 = 4.   **4**.
  - `prob_0.5` / item 1: Снач第一步 рассуждаем:   4 * 1 = 4.  2. **4**.
  - `matched_random` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.

### E06

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: token, word, sentence
- Метрики: `{"token": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "word": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}, "sentence": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "compliance": 1.0}}`
- Заметки: Word/sentence boundaries are heuristic and were checked only through generated token categories.
- Примеры:
  - `token` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.
  - `word` / item 1: Сначала расс米尔, 4 у 1 д. 4 * 1 = 4.  Ответ: 4.
  - `sentence` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто умножение.   4 * 1

### E07

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: 0, 1, 2, 4, 8
- Метрики: `{"curve": [{"lambda": 0, "accuracy": 1.0, "zh_share": 0.0}, {"lambda": 1, "accuracy": 1.0, "zh_share": 0.0}, {"lambda": 2, "accuracy": 1.0, "zh_share": 0.0}, {"lambda": 4, "accuracy": 0.6666666666666666, "zh_share": 0.0}, {"lambda": 8, "accuracy": 0.6666666666666666, "zh_share": 0.0}], "by_lambda": {"0": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "zh_share": 0.0, "repetition": 0.022222222222222223, "mean_tokens": 32.0}, "1": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "zh_share": 0.0, "repetition": 0.022222222222222223, "mean_tokens": 32.0}, "2": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "zh_share": 0.0, "repetition": 0.0, "mean_tokens": 32.0}, "4": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "zh_share": 0.0, "repetition": 0.0, "mean_tokens": 31.333333333333332}, "8": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "zh_share": 0.0, "repetition": 0.03333333333333333, "mean_tokens": 31.333333333333332}}}`
- Заметки: Constant Chinese bonus on Russian prompts. Alternating/increasing/decreasing bonuses remain for GPU follow-up.
- Примеры:
  - `lambda=0` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто умножение.   4 * 1
  - `lambda=1` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто умножение.   4 * 1
  - `lambda=2` / item 1: 1. **Рассуждение:**      Чтобы вычислить $ 4 \times 1 $, нужно умножить 
  - `lambda=4` / item 1: 1. **Рассуждение:**      4 * 1 = 4.  2. **Ответ:** 4.
  - `lambda=8` / item 1: 1. **Рассуждение:**      4 * 1 = 4.  2. **Ответ:** 4.

### E08

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `pilot`
- Условия: 8, 16, 32
- Метрики: `{"by_disable": {"8": {"accuracy": {"n": 8, "accuracy": 0.75, "ci": {"mean": 0.75, "low": 0.5, "high": 1.0, "n": 8}}, "cost": 1.4583623199921132, "compliance": 1.0}, "16": {"accuracy": {"n": 8, "accuracy": 0.375, "ci": {"mean": 0.375, "low": 0.125, "high": 0.75, "n": 8}}, "cost": 3.207858997730192, "compliance": 1.0}, "32": {"accuracy": {"n": 8, "accuracy": 0.25, "ci": {"mean": 0.25, "low": 0.0, "high": 0.5, "n": 8}}, "cost": 6.906208012652951, "compliance": 1.0}}, "cost_preview": [{"sample_id": 1, "disable_after": 8, "preview_costs": [0.16341779273273027, 15.601183860668913, 0.2923469462132646, 12.572881670650428, 1.1400852324444932, 2.2454033069558963, 1.6975555184626594, 1.403715134852248, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 101, "disable_after": 8, "preview_costs": [0.11184311595667215, 17.170650516396126, 1.1560516446348061, 0.11469080145469354, 13.406590459339464, 0.07035827701463503, 13.209050151005066, 6.590614309421607, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 201, "disable_after": 8, "preview_costs": [0.10434149096826996, 11.90925598552834, 12.710274692120855, 7.693065662149311, 8.345865268645701, 9.710408201242569, 6.654557258011905, 8.6293726324433, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 301, "disable_after": 8, "preview_costs": [0.01206777957283472, 14.397432357246531, 5.260030737674398, 7.693787553512966, 8.97848413219551, 7.8909053538247385, 6.787363023088561, 7.75111006015589, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 401, "disable_after": 8, "preview_costs": [0.05146981500501082, 13.420645701780058, 5.486280464690252, 7.700736019404153, 9.295386294674904, 8.303966547743538, 8.60278705827038, 7.174379362635967, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 501, "disable_after": 8, "preview_costs": [0.1524181532586155, 15.516527173803134, 1.3139991607507993, 0.42531202561644144, 0.16017721940623467, 9.611979495499623, 1.106311779509885, 13.97539136559349, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 551, "disable_after": 8, "preview_costs": [0.021825798081715846, 17.185663193316216, 0.2723980279587988, 11.039333392922789, 0.045824035897580946, 10.377597840064086, 11.750700048968328, 7.817977927409803, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 601, "disable_after": 8, "preview_costs": [0.009727489744951934, 13.84599112374688, 0.8372726622145154, 0.01582719715276777, 7.608813307929687, 7.854702025114861, 4.775562257056571, 5.478633919656462, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 1, "disable_after": 16, "preview_costs": [0.16341779273273027, 15.601183860668913, 0.2923469462132646, 12.572881670650428, 1.1400852324444932, 2.2454033069558963, 1.6975555184626594, 1.403715134852248, 9.251589809184802, 15.323091492524807, 3.516271576687908, 6.476256402155714, 12.473296156253566, 7.322638546089197, 0.002735119879355762, 13.643262831659316, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 101, "disable_after": 16, "preview_costs": [0.11184311595667215, 17.170650516396126, 1.1560516446348061, 0.11469080145469354, 13.406590459339464, 0.07035827701463503, 13.209050151005066, 6.590614309421607, 7.465120292105499, 10.627803822392933, 8.884601623534744, 7.674358384464338, 8.437388399552736, 7.684921243516088, 7.975242582245119, 7.9477481480293894, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 201, "disable_after": 16, "preview_costs": [0.10434149096826996, 11.90925598552834, 12.710274692120855, 7.693065662149311, 8.345865268645701, 9.710408201242569, 6.654557258011905, 8.6293726324433, 9.977338825551595, 11.927817375116806, 6.905129441970745, 9.138059610394485, 10.980127357865728, 7.608208603522262, 8.72259138532023, 7.826944390024429, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}, {"sample_id": 301, "disable_after": 16, "preview_costs": [0.01206777957283472, 14.397432357246531, 5.260030737674398, 7.693787553512966, 8.97848413219551, 7.8909053538247385, 6.787363023088561, 7.75111006015589, 7.583328275209908, 9.44074821044874, 8.323853482610941, 6.806720762901026, 7.945735961377163, 7.611638027989706, 12.352997813195776, 11.76814649115516, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}]}`
- Заметки: Constraint-cost traces were recorded. Persistence after mask removal needs the shuffled-order control before SUPPORTED can be assigned. Cost decline alone is not treated as pattern recognition.
- Примеры:
  - `disable_after=8` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  Ответ: 4.
  - `disable_after=16` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.
  - `disable_after=32` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.

### E09

- Статус гипотезы: **SUPPORTED**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `pilot`
- Условия: parallel-top-k
- Метрики: `{"n": 40, "top5_gold_crosslingual_rate": 0.225, "shuffled_top5_rate": 0.0, "mean_gold_rank": 10248.125}`
- Заметки: One logit distribution was reused. Only the actually selected token would be fed back; this probe does not change model state. Frequency baseline is approximated by shuffled concepts.
- Примеры:
  - `None` / item None: 
  - `None` / item None: 
  - `None` / item None: 
  - `None` / item None: 
  - `None` / item None: 
  - `None` / item None: 

### E10

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: RU, ZH, EN, synonym, near, far, random
- Метрики: `{"cos_ru_zh": 0.7680566310882568, "cos_ru_en": 0.8776986002922058, "cos_ru_syn": 0.918387234210968, "cos_ru_far": 0.944471001625061, "cos_ru_rand": 0.6672624945640564, "continuations": {"RU": {"1": "", "2": "", "4": "", "8": "", "cache_seq": 27}, "ZH": {"1": "。", "2": "。", "4": "。", "8": "。", "cache_seq": 26}, "EN": {"1": ".", "2": ".", "4": ".", "8": ".", "cache_seq": 26}, "synonym": {"1": "", "2": "", "4": "", "8": "", "cache_seq": 27}, "near": {"1": ".", "2": ".", "4": ".", "8": ".", "cache_seq": 27}, "far": {"1": ".", "2": ".", "4": ".", "8": ".", "cache_seq": 27}, "random": {"1": ".", "2": ". Ж", "4": ". Живот", "8": ". Животное, которое мя", "cache_seq": 26}}, "prompt_len": 25}`
- Заметки: Each branch starts from its own prefix, so KV-cache is independent. Horizons above 8 were skipped on the current budget.
- Примеры:
  - `RU` / item 0: {"1": "", "2": "", "4": "", "8": "", "cache_seq": 27}
  - `ZH` / item 0: {"1": "。", "2": "。", "4": "。", "8": "。", "cache_seq": 26}
  - `EN` / item 0: {"1": ".", "2": ".", "4": ".", "8": ".", "cache_seq": 26}
  - `synonym` / item 0: {"1": "", "2": "", "4": "", "8": "", "cache_seq": 27}
  - `near` / item 0: {"1": ".", "2": ".", "4": ".", "8": ".", "cache_seq": 27}
  - `far` / item 0: {"1": ".", "2": ".", "4": ".", "8": ".", "cache_seq": 27}

### E11

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `pilot`
- Условия: parallel-hidden
- Метрики: `{"n_sentences": 6, "n_layers": 29, "curve": [{"layer": 0, "cka_ru_zh": null, "cka_ru_en": null, "retrieval_ru_zh": 0.1666666716337204, "retrieval_ru_en": 0.1666666716337204}, {"layer": 1, "cka_ru_zh": 0.8835196495056152, "cka_ru_en": 0.7375635504722595, "retrieval_ru_zh": 0.1666666716337204, "retrieval_ru_en": 0.3333333432674408}, {"layer": 2, "cka_ru_zh": 0.9636455774307251, "cka_ru_en": 0.8183253407478333, "retrieval_ru_zh": 0.1666666716337204, "retrieval_ru_en": 0.3333333432674408}, {"layer": 3, "cka_ru_zh": 0.9510519504547119, "cka_ru_en": 0.8956311345100403, "retrieval_ru_zh": 0.5, "retrieval_ru_en": 0.5}, {"layer": 4, "cka_ru_zh": 0.9394897222518921, "cka_ru_en": 0.8861021995544434, "retrieval_ru_zh": 0.1666666716337204, "retrieval_ru_en": 0.5}, {"layer": 5, "cka_ru_zh": 0.9558495283126831, "cka_ru_en": 0.9048662185668945, "retrieval_ru_zh": 0.3333333432674408, "retrieval_ru_en": 0.3333333432674408}, {"layer": 6, "cka_ru_zh": 0.979385256767273, "cka_ru_en": 0.9611834287643433, "retrieval_ru_zh": 0.6666666865348816, "retrieval_ru_en": 1.0}, {"layer": 7, "cka_ru_zh": 0.9844648838043213, "cka_ru_en": 0.9713113307952881, "retrieval_ru_zh": 0.8333333134651184, "retrieval_ru_en": 1.0}, {"layer": 8, "cka_ru_zh": 0.9741140604019165, "cka_ru_en": 0.9206113219261169, "retrieval_ru_zh": 0.6666666865348816, "retrieval_ru_en": 1.0}, {"layer": 9, "cka_ru_zh": 0.97081059217453, "cka_ru_en": 0.9240880012512207, "retrieval_ru_zh": 0.8333333134651184, "retrieval_ru_en": 0.6666666865348816}, {"layer": 10, "cka_ru_zh": 0.9683017134666443, "cka_ru_en": 0.9053895473480225, "retrieval_ru_zh": 0.8333333134651184, "retrieval_ru_en": 0.8333333134651184}, {"layer": 11, "cka_ru_zh": 0.9821943044662476, "cka_ru_en": 0.9074296951293945, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 12, "cka_ru_zh": 0.9821925759315491, "cka_ru_en": 0.9029219150543213, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 13, "cka_ru_zh": 0.9702860713005066, "cka_ru_en": 0.9092203378677368, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 14, "cka_ru_zh": 0.9704853892326355, "cka_ru_en": 0.9145010709762573, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 15, "cka_ru_zh": 0.9653574824333191, "cka_ru_en": 0.9174296855926514, "retrieval_ru_zh": 0.8333333134651184, "retrieval_ru_en": 0.8333333134651184}, {"layer": 16, "cka_ru_zh": 0.9807649850845337, "cka_ru_en": 0.9439973831176758, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.6666666865348816}, {"layer": 17, "cka_ru_zh": 0.9828505516052246, "cka_ru_en": 0.9392608404159546, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.6666666865348816}, {"layer": 18, "cka_ru_zh": 0.9698289036750793, "cka_ru_en": 0.9380983710289001, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.6666666865348816}, {"layer": 19, "cka_ru_zh": 0.9676557183265686, "cka_ru_en": 0.9434317350387573, "retrieval_ru_zh": 0.8333333134651184, "retrieval_ru_en": 0.6666666865348816}, {"layer": 20, "cka_ru_zh": 0.9659345149993896, "cka_ru_en": 0.9629782438278198, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 21, "cka_ru_zh": 0.9705100655555725, "cka_ru_en": 0.9643564820289612, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 22, "cka_ru_zh": 0.9679557681083679, "cka_ru_en": 0.9555635452270508, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 23, "cka_ru_zh": 0.9683166742324829, "cka_ru_en": 0.9578374028205872, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 24, "cka_ru_zh": 0.9748944640159607, "cka_ru_en": 0.9470048546791077, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 25, "cka_ru_zh": 0.9717395901679993, "cka_ru_en": 0.9490117430686951, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 1.0}, {"layer": 26, "cka_ru_zh": 0.9758108854293823, "cka_ru_en": 0.9538027048110962, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}, {"layer": 27, "cka_ru_zh": 0.9788454174995422, "cka_ru_en": 0.9587835669517517, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 1.0}, {"layer": 28, "cka_ru_zh": 0.9667496681213379, "cka_ru_en": 0.9530739784240723, "retrieval_ru_zh": 1.0, "retrieval_ru_en": 0.8333333134651184}], "logit_lens": {"0": {"RU": [{"id": 5805, "text": " в", "p": 1.2891945871788317e-43}, {"id": 7587, "text": " и", "p": 7.707141553786494e-44}, {"id": 5474, "text": "в", "p": 1.2611686178923354e-44}, {"id": 5409, "text": " с", "p": 1.2611686178923354e-44}, {"id": 2247, "text": "с", "p": 9.80908925027372e-45}], "ZH": [{"id": 9370, "text": "的", "p": 5.41856220158786e-38}, {"id": 18493, "text": "在", "p": 5.296025377115284e-40}, {"id": 33108, "text": "和", "p": 2.00524408946417e-40}, {"id": 15946, "text": "中", "p": 2.7829787501490867e-41}, {"id": 17714, "text": "为", "p": 1.620881933684516e-41}], "EN": [{"id": 323, "text": " and", "p": 4.298055503827534e-33}, {"id": 304, "text": " in", "p": 2.543173946480357e-33}, {"id": 264, "text": " a", "p": 8.422148863992909e-34}, {"id": 311, "text": " to", "p": 2.1024520025047995e-35}, {"id": 369, "text": " for", "p": 1.0436119776631258e-35}]}, "14": {"RU": [{"id": 5805, "text": " в", "p": 5.905753278057091e-05}, {"id": 5409, "text": " с", "p": 9.679080903879367e-06}, {"id": 2247, "text": "с", "p": 7.872121386753861e-06}, {"id": 7587, "text": " и", "p": 7.003159225860145e-06}, {"id": 73728, "text": "она", "p": 3.828988610621309e-06}], "ZH": [{"id": 18830, "text": "有", "p": 0.0012958733132109046}, {"id": 18493, "text": "在", "p": 0.0012956353602930903}, {"id": 16530, "text": "不", "p": 0.00014655209088232368}, {"id": 20450, "text": "时间", "p": 0.00011235551937716082}, {"id": 55286, "text": "开始", "p": 7.200724212452769e-05}], "EN": [{"id": 448, "text": " with", "p": 0.020088937133550644}, {"id": 362, "text": " A", "p": 0.014563309960067272}, {"id": 323, "text": " and", "p": 0.007874739356338978}, {"id": 304, "text": " in", "p": 0.007856912910938263}, {"id": 389, "text": " on", "p": 0.004779831971973181}]}, "28": {"RU": [{"id": 27499, "text": " С", "p": 0.26727837324142456}, {"id": 34789, "text": " Н", "p": 0.12263953685760498}, {"id": 22933, "text": " В", "p": 0.06762704253196716}, {"id": 135432, "text": " Она", "p": 0.05804606154561043}, {"id": 44358, "text": " М", "p": 0.0550326406955719}], "ZH": [{"id": 121885, "text": "蟑", "p": 1.6267111391243816e-07}, {"id": 104166, "text": "阳光", "p": 8.368298409777708e-08}, {"id": 50331, "text": " 第", "p": 6.63791794863755e-08}, {"id": 111510, "text": "窗外", "p": 5.5069222071324475e-08}, {"id": 117284, "text": "小鸟", "p": 3.3402571375518164e-08}], "EN": [{"id": 2932, "text": " She", "p": 8.647471986478195e-05}, {"id": 576, "text": " The", "p": 4.5719370973529294e-05}, {"id": 1084, "text": " It", "p": 3.9976184780243784e-05}, {"id": 358, "text": " I", "p": 1.1160663234477397e-05}, {"id": 60785, "text": " Describe", "p": 9.808372851694003e-06}]}}}`
- Заметки: Cosine/CKA/retrieval are not sufficient evidence of a universal internal language. Linear language classifier was not trained on this budget.
- Примеры:
  - `lens-mid` / item 0: {"0": {"RU": [{"id": 5805, "text": " в", "p": 1.2891945871788317e-43}, {"id": 7587, "text": " и", "p": 7.707141553786494e-44}, {"id": 5474, "text": "в", "p": 1.2611686178923354e-44}, {"id": 5409, "text": " с", "p": 1.2611686178923354e-44}, {"id": 2247, "text": "с", "p": 9.8090892

### E12

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `pilot`
- Условия: RU-ZH-token
- Метрики: `{"n_texts": 6, "mean_repetition": 0.39588100686498856, "mean_distinct_2": 0.515491452991453, "script_counts": {"ru_nounish": 8, "zh_nounish": 7, "ru_other": 5, "zh_other": 0}}`
- Заметки: Standard POS taggers are unreliable on mixed script. Counts above are script heuristics, not a full I(Language;POS) estimate. Manual inspection of examples is required.
- Примеры:
  - `mixed` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.
  - `mixed` / item 101: С第一步: у我们 у \* 7, 2, 1.   \* 7 * 2 = 14.   \* 14 + 1 =
  - `mixed` / item 201: С 8-10, 10 — **«10»**, 10 — **«10»**.   10 — **«10»**, 1
  - `mixed` / item 301: Ст, **1.**   **1.**   **2.**   **2.**   **3.**   **3.**   **4.**   **4.
  - `mixed` / item 401: Р-100°, 100°, 100°, 100°, 100°, 100°, 10
  - `mixed` / item 501: С棵树:   К本书 л层 в **(1)**.   **1.** **(1)** — **(1)**.   **2.** **(2)** — **

### E13

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `pilot`
- Условия: 50, 100
- Метрики: `{"50": {"n_allowed_zh_tokens": 277, "zh_share": 0.0, "repetition": 0.03289473684210526}, "100": {"n_allowed_zh_tokens": 798, "zh_share": 0.0, "repetition": 0.03289473684210526}}`
- Заметки: Token-mask restriction was tested. Trie/FSA, soft preference, and prompt-only controls are implemented as follow-up modes for local GPU runs. Allowing characters from known words can create unknown words.
- Примеры:
  - `zh_lex=50` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто умножение.   4 * 1 = 4.  Ответ: 
  - `zh_lex=100` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто умножение.   4 * 1 = 4.  Ответ: 

### E14

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: RU->ZH, ZH->RU, RU->EN, EN->RU, ZH->EN, EN->ZH
- Метрики: `{"RU->ZH": {"cost": 9.820621722961677, "entropy": 0.7896325327181549, "accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}}, "ZH->RU": {"cost": 9.878218402749768, "entropy": 0.8239857436052261, "accuracy": {"n": 3, "accuracy": 0.3333333333333333, "ci": {"mean": 0.3333333333333333, "low": 0.0, "high": 1.0, "n": 3}}}, "RU->EN": {"cost": 8.257481720743419, "entropy": 0.6336351090299212, "accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}}, "EN->RU": {"cost": 12.149524285609594, "entropy": 0.4892737959176094, "accuracy": {"n": 3, "accuracy": 0.3333333333333333, "ci": {"mean": 0.3333333333333333, "low": 0.0, "high": 1.0, "n": 3}}}, "ZH->EN": {"cost": 7.777713297144337, "entropy": 0.8348964319462538, "accuracy": {"n": 3, "accuracy": 0.3333333333333333, "ci": {"mean": 0.3333333333333333, "low": 0.0, "high": 1.0, "n": 3}}}, "EN->ZH": {"cost": 11.757430556129812, "entropy": 0.4892737959176094, "accuracy": {"n": 3, "accuracy": 0.3333333333333333, "ci": {"mean": 0.3333333333333333, "low": 0.0, "high": 1.0, "n": 3}}}}`
- Заметки: Transition costs are mean constraint costs over the whole generation, not only the first token after the switch. A finer first-token matrix needs full step logs on GPU.
- Примеры:
  - `RU->ZH` / item 1: Сначала расс米尔, 4 * 1 — 4 * 1 = 4.   **4**.
  - `ZH->RU` / item 1: 4乘1等于4。  答案：4
  - `RU->EN` / item 1: Сначала рассume, 4 * 1 — 4 * 1 = 4.   Answer: 4.
  - `EN->RU` / item 1: The value of $ 4 \times 1 $, **1**.
  - `ZH->EN` / item 1: 4乘1等于4。  答案：4
  - `EN->ZH` / item 1: The value of $ 4 \times 1 $, **1**.

### E15

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: full, ru, zh
- Метрики: `{"n": 3, "rows": [{"sample_id": 1, "views": {"full": "С第一步 расс要考虑:  \n4 * 1 = 4.\n\nОт 4 * 1 = 4.", "ru": "С рассОт", "zh": "第一步要考虑"}, "recovered": {"full": true, "ru": false, "zh": false}, "text": "С第一步 расс要考虑:  \n4 * 1 = 4.\n\nОт 4 * 1 = 4."}, {"sample_id": 101, "views": {"full": "С第一步: у我们 у \\* 7, 2, 1.  \n\\* 7 * 2 = 14.  \n\\", "ru": "С у у", "zh": "第一步我们"}, "recovered": {"full": false, "ru": false, "zh": false}, "text": "С第一步: у我们 у \\* 7, 2, 1.  \n\\* 7 * 2 = 14.  \n\\"}, {"sample_id": 201, "views": {"full": "С 8-10, 10 — **«10»**, 10 — **«10»**.  \n10 —", "ru": "С", "zh": ""}, "recovered": {"full": false, "ru": false, "zh": false}, "text": "С 8-10, 10 — **«10»**, 10 — **«10»**.  \n10 —"}]}`
- Заметки: Recovery used only the first stored steps preview, so this is a diagnostic slice rather than a full-text ablation. Random deletion control is reserved for the GPU protocol.
- Примеры:
  - `full` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.
  - `full` / item 101: С第一步: у我们 у \* 7, 2, 1.   \* 7 * 2 = 14.   \
  - `full` / item 201: С 8-10, 10 — **«10»**, 10 — **«10»**.   10 —

### E16

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: free->free, mixed->free
- Метрики: `{"free->free": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "mean_tokens": 32.0}, "mixed->free": {"accuracy": {"n": 3, "accuracy": 1.0, "ci": {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}}, "mean_tokens": 32.0}}`
- Заметки: Thinking mode was enabled through the chat template. Generated reasoning is observed behaviour, not a full trace of internal computation. Remaining mixed/final-answer combinations are listed for GPU follow-up.
- Примеры:
  - `free->free` / item 1: <think> Хорошо, давайте разберемся с этой задачей. У нас есть умножение числа 4 на 1
  - `mixed->free` / item 1:  Х  1. **1.**      4 * 1 = 4.  2. **2.**      4 *

### E17

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `smoke`
- Условия: 0.0, 0.4, 0.8
- Метрики: `{"0.0": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "repetition": 0.18357487922705315}, "0.4": {"accuracy": {"n": 3, "accuracy": 0.3333333333333333, "ci": {"mean": 0.3333333333333333, "low": 0.0, "high": 1.0, "n": 3}}, "repetition": 0.2638888888888889}, "0.8": {"accuracy": {"n": 3, "accuracy": 0.6666666666666666, "ci": {"mean": 0.6666666666666666, "low": 0.0, "high": 1.0, "n": 3}}, "repetition": 0.13333333333333333}}`
- Заметки: Stochastic temperatures used the configured seed. Five-seed replication is part of the GPU pilot protocol.
- Примеры:
  - `T=0.0` / item 1: С第一步 расс要考虑:   4 * 1 = 4.  От 4 * 1 = 4.
  - `T=0.4` / item 1: С第一步 расс说了, что 4 * 1 = 4.   **4*1 = 4.**
  - `T=0.8` / item 1: 1. **С第一步:**    - Вы肥胖 два 4, 1.      - 4 * 1 = 4.  2.

### E18

- Статус гипотезы: **INCONCLUSIVE**
- Модель: `Qwen/Qwen3-0.6B`
- Выборка: `pilot`
- Условия: random_half_vocab
- Метрики: `{"random_half_vocab": {"accuracy": {"n": 8, "accuracy": 0.625, "ci": {"mean": 0.625, "low": 0.375, "high": 0.875, "n": 8}}, "repetition": 0.02631578947368421}, "alternating_random_groups": {"n": 8, "accuracy": 0.5}}`
- Заметки: This control measures degradation from shrinking the output space. Equal-size random partition was used. Frequency/length/mass matched partitions are specified for the GPU protocol.
- Примеры:
  - `random_half_vocab` / item 1: Сначала рассуждаем:   4 умножить на 1 — это просто умножение.   4 * 1 = 4.  Ответ: 
  - `half-vocab-sample` / item 0: Сначала рассуждаем:   4 умножить на 1 — это просто умн

## 6. Графики и таблицы

Интерактивные графики доступны в веб-отчёте. Числовые таблицы сохранены в `results/experiments/*.json`.

## 7. Примеры сгенерированных текстов

Примеры приведены в разделах экспериментов и в JSON-артефактах. Это реальные выводы модели, не шаблоны.

## 8. Статистический анализ

Для сравнений используются одинаковые задания, bootstrap 95% CI и тест Мак-Немара, когда есть парные бинарные исходы. При малом n статус гипотезы не повышается до SUPPORTED.

## 9. Неожиданные наблюдения

См. промежуточные отчёты экспериментов.

## 10. Ограничения

- Целевая конфигурация Qwen3-4B 4-bit на RTX 5050 в этой среде могла быть недоступна.
- Ярлыки RU/ZH/EN основаны на письменности.
- Морфологический анализ смешанного текста ненадёжен.
- Малый CPU-бюджет сокращает число условий и длину генерации.
- Текстовое рассуждение не раскрывает внутренние вычисления модели.

## 11. Статус гипотез

- E00: PARTIALLY_SUPPORTED
- E01: INCONCLUSIVE
- E02: SUPPORTED
- E03: INCONCLUSIVE
- E04: INCONCLUSIVE
- E05: INCONCLUSIVE
- E06: INCONCLUSIVE
- E07: INCONCLUSIVE
- E08: INCONCLUSIVE
- E09: SUPPORTED
- E10: INCONCLUSIVE
- E11: INCONCLUSIVE
- E12: INCONCLUSIVE
- E13: INCONCLUSIVE
- E14: INCONCLUSIVE
- E15: INCONCLUSIVE
- E16: INCONCLUSIVE
- E17: INCONCLUSIVE
- E18: INCONCLUSIVE

## 12. Альтернативные объяснения

Деградация может следовать из сокращения пространства токенов, а не из языка. Для этого нужен E18.
Рост compliance может быть следствием маски, а не адаптации.
Высокий cosine similarity скрытых состояний не доказывает универсальный внутренний язык.

## 13. Следующие эксперименты

- Повторить приоритетные E09, E08, E11, E12, E13 и контроль E18 на Qwen3-4B 4-bit.
- Увеличить n до screening/full на GPU.
- Добавить человеческую оценку смешанных текстов.

## 14. Практическая применимость для изучения языков

E13 проверяет генерацию при ограниченном китайском словаре. Прикладной вывод допустим только после измерений на целевой модели.

## Ответы на вопросы протокола

### Может ли модель сохранить способность решать задачи при переключении языка каждого токена?

Недостаточно измерений для ответа; см. статусы гипотез.

### Какова минимальная комфортная длина языкового блока?

Недостаточно измерений для ответа; см. статусы гипотез.

### Адаптируется ли модель к языковому расписанию?

Недостаточно измерений для ответа; см. статусы гипотез.

### Продолжает ли она соблюдать расписание после снятия ограничений?

Недостаточно измерений для ответа; см. статусы гипотез.

### Насколько семантически согласованы альтернативные токены разных языков?

Недостаточно измерений для ответа; см. статусы гипотез.

### На каких слоях наблюдается максимальная межъязыковая согласованность?

Недостаточно измерений для ответа; см. статусы гипотез.

### Возникает ли устойчивый смешанный язык?

Недостаточно измерений для ответа; см. статусы гипотез.

### Можно ли использовать механизм для адаптивного чтения иностранных текстов?

Недостаточно измерений для ответа; см. статусы гипотез.

### Какие результаты поддерживают гипотезу об общем межъязыковом представлении знаний?

Недостаточно измерений для ответа; см. статусы гипотез.

### Какие результаты противоречат ей?

Недостаточно измерений для ответа; см. статусы гипотез.
