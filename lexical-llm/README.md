# lexical-llm

Исследование персонализированного упрощения китайского текста ограничением декодирования локальной LLM.

Целевой протокол: `Qwen/Qwen3-4B`, 4-bit, thinking выключен, RTX 5050 8 GB. Если CUDA недоступна, система запускает ту же процедуру на доступном устройстве и явно отделяет эти измерения от целевой конфигурации. Синтетические результаты не подставляются.

## Данные

Зафиксированный пакет лежит в `data/`. Проверка:

```bash
python data/verify.py
```

`datasets/` используется для генерации, `keys/` — только для оценки, `profiles/` — для ограничений. Разделение dev/test не пересобирается.

## Установка

```bash
cd lexical-llm
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

На GPU дополнительно: `pip install bitsandbytes`.

## Команды

```bash
export PYTHONPATH=.
python -m src.cli prepare
python -m src.cli doctor
python -m src.cli analyze-tokenizer
python -m src.cli run --phase smoke
python -m src.cli evaluate
python -m src.cli report
python -m src.cli serve
python -m src.cli run-all --resume
```

Целевой GPU-протокол: `./scripts/run_local_gpu.sh`

## Интерфейс

```bash
bun ./build.ts
```

Статический отчёт открывается из `dist/` и не требует модели. Живая генерация нуждается в `python -m src.cli serve`.

## Документы

- [SPEC.md](SPEC.md)
- [RESEARCH.md](RESEARCH.md)
- [RESULTS.md](RESULTS.md)
- [hypotheses.yaml](hypotheses.yaml)
