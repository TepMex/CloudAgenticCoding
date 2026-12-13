# SPEC: babel-civilizations

## Purpose

Babel is a local research platform for studying how language can emerge among artificial agents that interact with each other and with a world. Researchers use it to run long CPU experiments, inspect messages and metrics, and compare independent civilizations. Agents learn from scratch. Human texts, pretrained language models, ready-made embeddings, and predefined message meanings are not used.

The project folder is `babel-civilizations`. The runnable program is named `babel`.

## Requirements

1. Agents receive the world only through sensors or rendered sensory views. Object identifiers, class names, human words, hidden simulation parameters, and the true meaning of messages are not network inputs.
2. Communication in the scientific mode carries discrete symbols only. Hidden states, logits, and gradients are not transmitted between agents.
3. Neural networks start from random weights. Independent-weight mode uses separate initialization per agent.
4. Reward depends on task success. Reward is not given for matching human semantic categories or for producing particular words.
5. Experiments E01 through E07 are runnable scenarios with the properties described in the research brief: emergent naming, compositional language, multimodal grounding, spatial language, emergent syntax, cultural transmission, and independent civilizations.
6. Training supports REINFORCE with a baseline, actor-critic, PPO, and a separate Gumbel-Softmax comparison mode. Learning rate, batch size, discount, entropy coefficient, gradient clipping, rollout length, communication cost, exploration, and auxiliary loss weights are configurable.
7. Analysis records communication metrics, symbol usage, and latent-space summaries. Interpretations are never used as a training signal.
8. Control evaluations include communication disabled, random messages, shuffled messages, symbol-order permutation, noise, texture changes, coordinate randomization, sender or receiver replacement, novel combinations, and a hidden-state independence check.
9. Each experiment stores an identifier, full configuration, seed, engine version, commit hash, start time, status, metric history, checkpoints, intervention log, and a final report.
10. Checkpoints restore world state, weights, optimizer state, recurrent state, RNG state, learning buffers, and scheduler state. Pause, resume, crash recovery, forks, export, import, disk limits, and checkpoint rotation are supported.
11. The simulation continues when no browser is connected. UI update rate is independent of simulation speed. Runtime modes are maximum speed, limited background speed, and step mode.
12. The HTTP server listens on `0.0.0.0:8787` by default, prints local and LAN URLs, and allows host and port changes through configuration and CLI flags.
13. Control operations require an automatically generated administrator token. Observer access is optional. Access is limited to the local network by default. The program does not open ports to the public internet.
14. The web interface is in Russian. Source identifiers are in English. The interface is usable from other computers and phones on the local network.
15. A release build runs on CPU without CUDA, cloud services, paid APIs, Node.js, Python, or Docker.
16. The CLI provides `serve`, `benchmark`, `run`, `list`, `pause`, `resume`, `stop`, `checkpoint`, `fork`, `export`, `import`, `analyze`, and `compare`.
17. Installation, release build, launch, optional launchd setup, LAN access, backup, update, and removal are documented for macOS.
18. Automatic tests and a built-in benchmark are included. Reported metrics come from actual runs.

## Interfaces

### CLI

```text
babel serve [--host 0.0.0.0] [--port 8787] [--data-dir PATH]
babel benchmark
babel run <config.toml> [--seed N] [--steps N] [--data-dir PATH]
babel list [--data-dir PATH]
babel pause <id>
babel resume <id>
babel stop <id>
babel checkpoint <id>
babel fork <id> --name <name>
babel export <id> [--out PATH]
babel import <archive>
babel analyze <id>
babel compare <id1> <id2>
```

### HTTP

JSON REST under `/api`. Live updates use WebSocket `/api/ws`.

Observation endpoints may be used without a token when observer mode is enabled. Mutating endpoints require `Authorization: Bearer <token>` or `X-Babel-Token`.

### Files

- Experiment configuration: TOML
- Metadata: SQLite
- Checkpoints: bincode payload compressed with zstd
- Export archive: tar compressed with zstd
- Administrator token: `admin.token` in the data directory

### External integrations

None required. The system does not call external model APIs.

## Data model

- **Experiment**: id, name, scenario, seed, configuration, status, intervention flag, parent id, timestamps.
- **Agent**: role, energy, recurrent state, optional private weights.
- **Message**: sender, receiver or broadcast, discrete symbols, step, delivery status.
- **Metric sample**: experiment id, step, name, value.
- **Checkpoint**: experiment id, step, path, size.
- **Intervention**: experiment id, time, kind, detail.
- **World object**: researcher-facing id, geometry, physical properties, pose. Agents do not receive the researcher-facing id.

Persistence lives under the data directory, default `./data` relative to the process working directory, overridable with `--data-dir` or `BABEL_DATA_DIR`.

## UI / UX

Dark laboratory interface with these sections: Обзор, Мир, Агенты, Коммуникация, Словарь, Семантика, Грамматика, Эволюция, Цивилизации, Эксперименты, Аналитика, Системные ресурсы, Настройки.

The world view supports pan, zoom, agent selection, follow, field of view, sensor pixels, messages, communication lines, heatmaps, trajectories, pause, and step. Selecting an agent shows its sensory view, recent actions, energy, messages, hidden state, and reward history.

Researcher interventions are written to the intervention log, and the experiment is marked so it is not mixed with clean runs.

## Out of scope

- CUDA and required GPU execution. A compute-backend boundary is kept so a Metal backend can be added later.
- Public internet exposure, automatic port forwarding, and multi-user accounts beyond the administrator token and observer mode.
- Human-language pretraining and imported embedding models.
- Recording every frame and every activation by default.
- Claiming that a high task success rate alone demonstrates language, compositionality, or syntax.

## Acceptance criteria

1. `cargo build --release` succeeds.
2. Training and inference run on CPU without external ML services.
3. `babel serve` listens on port 8787 and prints local and LAN addresses.
4. The server binds all interfaces so local-network clients can connect, while non-local addresses are rejected when `lan_only` is enabled.
5. Agents start from random weights and update from task reward.
6. E01 and E02 can be launched from configuration files.
7. The interface and analysis output show messages produced by agents.
8. A checkpoint can be saved and restored, and training can continue.
9. Control evaluations can be executed and their measured accuracies stored.
10. Metrics and weights can be exported from a real run.
11. `cargo test` and `babel benchmark` run successfully.
12. Architecture and methodology documentation is present.
13. An E01 training run is compared with chance and with communication-disabled evaluation. Success above 90% is an experimental target, not a fabricated result. If learning does not reach that level, the measured outcome is reported as observed.
