# Progress

Updated: 2026-12-25

## Environment

- Target protocol: Qwen/Qwen3-4B, 4-bit NF4, RTX 5050 8 GB.
- This run: CPU only, `Qwen/Qwen3-0.6B`, float32, ~11 tok/s.
- These measurements are not Qwen3-4B results.

## Stages

- [x] Repository study
- [x] Project scaffold
- [x] Tokenizer analysis
- [x] Constrained decoding + tests
- [x] Datasets
- [x] Smoke test on a real model
- [x] Sequential E00–E18 on smoke; priority subset on pilot n=8
- [x] Report and UI
- [ ] GPU screening/full on the target model

## Resume notes

On a machine with CUDA:

```bash
python3 -m polyglot doctor
./scripts/run_local_gpu.sh
```

Do not fill reports with invented measurements. SQLite resume skips completed sample keys.
