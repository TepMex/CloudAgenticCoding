# Experiments

| ID | Scenario | Notes |
|---|---|---|
| E01 | `emergent_naming` | Two agents, one symbol, 8 colors, 4 shapes, 5 candidates |
| E02 | `compositional_language` | Four attributes, alphabet 8, length 4, 20% holdout |
| E03 | `multimodal_grounding` | Identical appearance, hidden physical properties |
| E04 | `spatial_language` | Spatial relations rendered as scenes |
| E05 | `emergent_syntax` | Role-sensitive events and reversed roles |
| E06 | `cultural_transmission` | Population with periodic replacement |
| E07 | `independent_civilizations` | Separate seeds and sensory variants |

Measured results from executed runs are recorded in `PROGRESS.md`. E01 seed 42 reached 0.617 against chance 0.20 and fell to 0.133 when communication was disabled. E02 remained near chance in the measured runs.

Chance accuracy for the five-candidate choice is 0.20.
