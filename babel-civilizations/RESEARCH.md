# Research methodology

## Question

Can agents invent a shared discrete code when success depends on communicating about objects they perceive, without being rewarded for matching human categories?

## Observations

Agents see rendered views. The sender and receiver see independently rendered instances, so pixel identity is not a reliable cue. Object identifiers and class names are not network inputs.

For multimodal grounding, the sender also receives contact measurements of mass, temperature, and friction. Those values are sensory consequences of the object's physical properties. The receiver does not receive them.

## Communication

Messages are discrete symbol sequences. Display syllables are a reversible rendering for the interface and are not shown to the agents.

## Reward

The reward is 1 for a correct choice and 0 otherwise, minus the configured message cost. No term rewards a particular symbol or a human label.

## What counts as evidence

Task success above chance is not, by itself, evidence of language, compositionality, or syntax.

Additional checks:

- accuracy falls when communication is disabled, replaced, or shuffled
- mutual information between messages and object properties
- topographic similarity and positional disentanglement
- accuracy on held-out combinations for compositional and role-sensitive tasks

Vocabulary hypotheses are computed after the fact and are not used as a training signal.

## Controls

The control suite evaluates communication disabled, random messages, shuffled messages, permuted symbol order, noise, texture shift, coordinate perturbation, sender replacement, and held-out combinations.
