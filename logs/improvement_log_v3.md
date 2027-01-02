# Improvement Log v3 (4-cell anchor, Beta(2,2) neutral start)

| Round | Date | Puzzle | spo | ent | ca | Sum \|dist-5.5\| | In [5,6] | Gave up | Req mix (L/H) | Actual mix (L/H) | Loops | Swaps | Calls | Tokens |
|---:|---|---|---:|---:|---:|---:|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-12-25 | dev-v3-1 | 3 | 3 | 2 | 8.5 | 0/3 | spo,ent,cur | 4/4 | 6/2 | 7 | 15 | 40 | 75768 |

- Total persona-rounds in [5,6]: **0/3**
- Mean sum |solves - 5.5| per round: **8.50**
- Player fingerprint: `31ad13583b3673531b0f7b96cf075fe28607bde13e544ada24567fde75b18d46`
- Code commit: `a35b858`

## Cell estimates (before -> after) & plain-English reasons

- **R1 (2026-12-25)**: Mean solves 2.67/8 (spo=3, ent=3, ca=2). Largest shift: own|low moved up 0.50->0.80 (n=+6/6); 3 censored. Below target 5-6, so next round favors more high-anchor clues (min 2 low kept). Mix requested={'high': 4, 'low': 4}, actual={'high': 2, 'low': 6}.
  - Cells: own|low: 0.50->0.80, own|high: 0.50->0.33, other|low: 0.50->0.27, other|high: 0.50->0.33
