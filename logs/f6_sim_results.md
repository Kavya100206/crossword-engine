# F6 200-Seed Simulated-Player Test (0 LLM calls)

Pool: 24 candidates/round, realistic H/direct-heavy (~80% tier H, ~20% tier B), 3/3/2 topic mix, censoring after give-up.

| Mode | All 3 in [5,6] (R5) | Persona-rounds in [5,6] (R5) | Persona-rounds in [5,6] (R1-R5) | Mean sum \|solves-5.5\| (R5) |
|---|---:|---:|---:|---:|
| learning | 13.0% | 51.7% | 52.6% | 3.770 |
| frozen | 9.5% | 46.5% | 49.5% | 4.140 |

## Mean observations per cell after 5 rounds (learning mode)

| Cell | Mean obs (after 5 rounds) |
|---|---:|
| `other|B|direct` | 7.84 |
| `other|B|indirect` | 5.57 |
| `other|H|direct` | 54.96 |
| `other|H|indirect` | 9.72 |
| `own|B|direct` | 4.04 |
| `own|B|indirect` | 2.79 |
| `own|H|direct` | 27.77 |
| `own|H|indirect` | 4.89 |
