# Benchmarks

`babel benchmark` measures the local CPU path and writes `data/benchmark.json`.

Reported fields:

- environment steps per second
- agent steps per second
- training samples per second
- inference latency
- training latency
- process memory
- checkpoint size

Values are measured on the machine that runs the command. They are not estimates.

One measured CPU run reported about 501 environment steps per second, about 0.17 ms inference latency per episode, a checkpoint payload of 428463 bytes, and a process resident size of about 6 MB during the short benchmark.

The compute backend is the in-process FP32 implementation. Burn and Candle were not required for the network sizes used here, and a local backend keeps gradient checks and deterministic CPU execution under direct control.
