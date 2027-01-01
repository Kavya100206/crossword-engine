# Frozen Baseline Log (learning off, round-0 state)

| Round | Date | Puzzle | spo | ent | ca | Sum |dist-5.5| In [5,6] | Gave up | Pred (spo/ent/ca) | Loops | Rej | Calls | Tokens |
|---:|---|---|---:|---:|---:|---:|---:|---|---|---:|---:|---:|---:|
| 1 | 2026-12-25 | base-1 | 5 | 6 | 5 | 1.5 | 3/3 | none | 5.55/5.50/5.63 | 3 | 7 | 19 | 21293 |
| 2 | 2026-12-26 | base-2 | 5 | 5 | 4 | 2.5 | 2/3 | none | 5.35/5.43/5.33 | 2 | 1 | 7 | 4258 |
| 3 | 2026-12-27 | base-3 | 5 | 4 | 5 | 2.5 | 2/3 | spo,ent | 5.36/5.47/5.40 | 3 | 6 | 22 | 32366 |
| 4 | 2026-12-28 | base-4 | 4 | 4 | 4 | 4.5 | 0/3 | none | 5.21/5.39/5.39 | 3 | 6 | 17 | 22309 |
| 5 | 2026-12-29 | base-5 | 4 | 7 | 4 | 4.5 | 0/3 | spo | 5.20/5.29/4.89 | 6 | 14 | 31 | 45207 |

- Total rounds: 5
- Total persona-rounds in [5,6]: **7/15**
- Mean total |solves - 5.5| per round: **3.10**
- Total live calls / tokens this log: **96 / 125,433**
- Player fingerprint: `31ad13583b3673531b0f7b96cf075fe28607bde13e544ada24567fde75b18d46`
- Code commit: `6522e07`

## Composition & Changes

- **R1 (2026-12-25)**: learning off (frozen round-0 state)  Composition: topics={'current_affairs': 3, 'entertainment': 2, 'sports': 3} tiers={'H': 8} styles={'direct': 7, 'indirect': 1}.
- **R2 (2026-12-26)**: learning off (frozen round-0 state)  Composition: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 2, 'H': 6} styles={'direct': 7, 'indirect': 1}.
- **R3 (2026-12-27)**: learning off (frozen round-0 state)  Composition: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 2, 'H': 6} styles={'direct': 8}.
- **R4 (2026-12-28)**: learning off (frozen round-0 state)  Composition: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 2, 'H': 6} styles={'direct': 7, 'indirect': 1}.
- **R5 (2026-12-29)**: learning off (frozen round-0 state)  Composition: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 2, 'H': 6} styles={'direct': 4, 'indirect': 4}.
