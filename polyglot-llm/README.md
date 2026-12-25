# polyglot-llm

Исследовательское приложение для проверки того, насколько языковая модель сохраняет знания и рассуждение, если во время генерации ограничивать доступный словарь по письменности.

Целевой протокол: `Qwen/Qwen3-4B`, 4-bit NF4, BF16, RTX 5050 8 GB. Если CUDA недоступна, система запускает ту же процедуру на CPU и модели `Qwen/Qwen3-0.6B` той же семьи. Такие числа нельзя читать как результат целевой конфигурации.

Ярлыки RU / ZH / EN приближают язык по письменности: кириллица, иероглифы Han, латиница.

## Установка

```bash
cd polyglot-llm
python3 -m pip install -r requirements.txt
```

На GPU дополнительно: `pip install bitsandbytes`.

## Команды

```bash
export PYTHONPATH=backend
python3 -m polyglot doctor
python3 -m polyglot analyze-tokenizer
python3 -m polyglot prepare-datasets
python3 -m polyglot run E02 --suite pilot
python3 -m polyglot run-all --suite smoke
python3 -m polyglot resume
python3 -m polyglot report
python3 -m polyglot serve
python3 -m polyglot audit
python3 -m polyglot prepare-datasets --protocol v2
python3 -m polyglot run E11 --protocol v2 --suite research
python3 -m polyglot run-all --protocol v2 --budget-hours 8
python3 -m polyglot resume --protocol v2
python3 -m polyglot compare --protocols v1,v2
python3 -m polyglot report --protocol v2
```

Linux: `./scripts/run.sh doctor`  
Windows: `.\scripts\run.ps1 doctor`  
Полный локальный GPU-протокол: `./scripts/run_local_gpu.sh`

## Отчёт

- [SPEC.md](SPEC.md)
- [RESEARCH.md](RESEARCH.md)
- [hypotheses.yaml](hypotheses.yaml)
- [PROGRESS.md](PROGRESS.md)
- [AUDIT.md](AUDIT.md)
- [METHODOLOGY_V2.md](METHODOLOGY_V2.md)
- [hypotheses_v2.yaml](hypotheses_v2.yaml)
- [RESEARCH_V2.md](RESEARCH_V2.md)
- [PROGRESS_V2.md](PROGRESS_V2.md)

Статический отчёт:

```bash
bun ./build.ts
bun ./serve.ts
```

Живая генерация требует локального `python3 -m polyglot serve` и загруженной модели. GitHub Pages показывает сохранённые результаты.

Веса модели и полные логиты в репозиторий не входят.
