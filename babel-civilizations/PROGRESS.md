# Progress

## Status

The workspace, training loop, experiments E01–E07, storage, CLI, server, and interface are implemented.

## Training notes

Chance accuracy for a five-candidate choice is 0.20. The numbers below come from CLI runs on this machine.

### E01, seed 42, 180000 steps

Experiment `46e34375-2c16-4eac-bcfc-c186974be08c`.

- Final control accuracy: 0.617
- Highest evaluation during training: 0.773 at step 152000
- Communication disabled: 0.133
- Random messages: 0.109
- Shuffled messages: 0.148
- Message noise: 0.445
- Sender replaced: 0.109

The protocol is above chance and depends on the sender's message. The experimental target of 0.90 was not reached.

### E02, seed 42, 80000 steps

Experiment `c368d1c8-d7bf-4bef-bbf3-467d137b3334`.

- Control accuracy: 0.211
- Unseen combinations: 0.164
- Communication disabled: 0.094

A second seed, 7, trained for 120000 steps and ended at 0.121. Compositional messages did not become reliably informative in these runs.

### Later scenarios, 8000 steps, seed 42

- E03 multimodal grounding: 0.234, communication disabled 0.203
- E04 spatial language after removing a candidate index mark: 0.746, communication disabled 0.383, sender replaced 0.180
- E05 emergent syntax: 0.637, communication disabled 0.352
- E06 cultural transmission: 0.223, communication disabled 0.141
- E07 independent civilizations: 0.277, communication disabled 0.102

Short runs of E03–E07 show that the scenarios execute and produce controls. They are not claims of stable language.

## Continuation

A later session can resume from checkpoints in the data directory and from this file. Scientific priority remains measured learning rather than interface completeness.
