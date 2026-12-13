# Architecture

Babel is a Cargo workspace. The simulation engine does not depend on connected browsers.

| Crate | Role |
|---|---|
| `babel-core` | Configuration, deterministic RNG, shared errors |
| `babel-world` | Object rendering and referential episodes |
| `babel-physics` | Fixed-step 2D world, spatial hash, grasp and contact |
| `babel-sensors` | Egocentric vision, hearing, touch, proprioception |
| `babel-brain` | CPU neural networks, explicit backpropagation, Adam |
| `babel-learning` | REINFORCE, actor-critic, PPO helpers, Gumbel-Softmax |
| `babel-language` | Discrete channel, noise, delay, display syllables |
| `babel-experiments` | E01–E07 training, evaluation, controls |
| `babel-analysis` | Communication metrics, vocabulary hypotheses, latent analysis |
| `babel-storage` | SQLite metadata, zstd checkpoints, tar.zst export |
| `babel-server` | Axum REST, WebSocket, embedded UI |
| `babel-cli` | Command-line entry point |

## Compute backend

The ML backend is a local FP32 implementation. It was chosen so training stays on CPU, gradients remain inspectable, and the binary does not depend on an external ML runtime. A backend boundary is the experiment trainer, which can later call a Metal implementation without changing the server.

## Runtime

Training runs on the server process. WebSocket snapshots are published on a timer and dropped for slow clients by simply sending the latest state. Closing the browser does not stop training.

Modes:

- `max`: the background loop advances several batches per tick
- `background`: fewer steps per tick
- `step`: the loop waits for an explicit step request

## Communication boundary

In the scientific path, the receiver observes candidate views and the discrete symbols that arrived through the channel. Sender hidden states are not passed to the receiver.
