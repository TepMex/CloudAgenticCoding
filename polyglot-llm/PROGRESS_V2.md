# PROGRESS_V2.md

Updated: 2026-12-25

## Environment

- Protocol: v2.0
- Target: Qwen3-4B NF4, RTX 5050 8 GB
- This run: CPU, Qwen3-0.6B float32
- CUDA: unavailable
- v1 results preserved under `results/experiments/`

## Stages

- [x] Unpack and verify `datasets/v2_synthetic/`
- [x] Independent methodology audit (`AUDIT.md`)
- [x] Pre-register `hypotheses_v2.yaml` and `METHODOLOGY_V2.md`
- [x] Versioned storage and resume
- [x] Dataset integration and natural corpora
- [x] Statistics v2
- [x] E11v2 research CPU slice, n_groups=32 / requested 500
- [x] E09v2 research CPU slice, n=32 / requested 500
- [x] E02v2 smoke
- [x] E08v2 smoke
- [x] E03v2 smoke
- [x] E18v2 smoke
- [x] E13v2 smoke
- [x] E19 research CPU slice
- [x] UI v2 tab
- [x] Real measurements
- [x] `RESEARCH_V2.md`

## Notes

CPU fallback is explicit. Smoke/pilot cannot confirm hypotheses. Synthetic and natural results are reported separately. GPU confirmatory runs remain: `./scripts/run_local_gpu_v2.sh`.
