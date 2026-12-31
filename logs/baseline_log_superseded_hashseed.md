> SUPERSEDED by the `zlib.crc32` seed determinism fix (`5ea8dc6`). Kept for audit trail only; do not compare against `run-dev`.

# Frozen Baseline Log (learning off, round-0 state)

| Round | Date | Puzzle | spo | ent | ca | Sum |dist-5.5| In [5,6] | Gave up | Pred (spo/ent/ca) | Loops | Rej | Calls | Tokens |
|---:|---|---|---:|---:|---:|---:|---:|---|---|---:|---:|---:|---:|
| 1 | 2026-12-25 | base-1 | 7 | 7 | 6 | 3.5 | 1/3 | none | 5.34/5.44/5.19 | 2 | 2 | 28 | 45730 |
| 2 | 2026-12-26 | base-2 | 6 | 4 | 4 | 3.5 | 1/3 | ent | 5.32/5.42/5.43 | 2 | 1 | 29 | 48796 |
| 3 | 2026-12-27 | base-3 | 4 | 3 | 4 | 5.5 | 0/3 | spo,ent | 5.32/5.33/5.29 | 3 | 4 | 20 | 25134 |
| 4 | 2026-12-28 | base-4 | 3 | 5 | 6 | 3.5 | 2/3 | spo | 5.42/4.95/5.48 | 3 | 5 | 20 | 26613 |
| 5 | 2026-12-29 | base-5 | 5 | 7 | 6 | 2.5 | 2/3 | spo | 5.28/5.43/5.14 | 3 | 10 | 32 | 53534 |

- Total rounds: 5
- Total persona-rounds in [5,6]: **6/15**
- Mean total |solves - 5.5| per round: **3.70**
- Total live calls / tokens this log: **129 / 199,807**
- Player fingerprint: `31ad13583b3673531b0f7b96cf075fe28607bde13e544ada24567fde75b18d46`

## Composition & Changes

- R1 (2026-12-25): topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 1, 'H': 7} styles={'direct': 6, 'indirect': 2} | learning off (frozen round-0 state)
- R2 (2026-12-26): topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 1, 'H': 7} styles={'direct': 6, 'indirect': 2} | learning off (frozen round-0 state)
- R3 (2026-12-27): topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 2, 'H': 6} styles={'direct': 7, 'indirect': 1} | learning off (frozen round-0 state)
- R4 (2026-12-28): topics={'current_affairs': 3, 'entertainment': 1, 'sports': 4} tiers={'B': 2, 'H': 6} styles={'direct': 6, 'indirect': 2} | learning off (frozen round-0 state)
- R5 (2026-12-29): topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 1, 'H': 7} styles={'direct': 7, 'indirect': 1} | learning off (frozen round-0 state)
