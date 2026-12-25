# Progress

Updated: 2026-12-25

## Environment

- Target: Qwen3-4B 4-bit NF4, RTX 5050 8 GB.
- This run: CPU, Qwen3-4B Q4_K_M via llama.cpp, ~3 tok/s.
- These measurements are not RTX 5050 NF4 results.

## Stages

- [x] Frozen dataset unpacked and verified
- [x] Tokenizer analysis
- [x] Constrained decoding, UTF-8 guard, tests
- [x] Smoke E00–E22 on V1000
- [x] Development V1000: E00–E08, E11–E13
- [x] Evaluation and RESULTS.md
- [x] Static research UI
- [ ] Development V500/V2000, optimization, held-out final, literary, model scaling
- [ ] Target GPU protocol

## Resume

```bash
./scripts/run_local_gpu.sh
```
