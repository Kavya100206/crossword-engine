# Improvement Log (run-dev, learning on)

| Round | Date | Puzzle | spo | ent | ca | Sum |dist-5.5| In [5,6] | Gave up | Pred (spo/ent/ca) | Loops | Rej | Calls | Tokens |
|---:|---|---|---:|---:|---:|---:|---:|---|---|---:|---:|---:|---:|
| 1 | 2026-12-25 | dev-1 | 5 | 6 | 5 | 1.5 | 3/3 | none | 5.55/5.50/5.63 | 3 | 7 | 0 | 0 |
| 2 | 2026-12-26 | dev-2 | 6 | 4 | 3 | 4.5 | 1/3 | ent | 4.85/4.95/4.88 | 1 | 0 | 17 | 19109 |
| 3 | 2026-12-27 | dev-3 | 3 | 2 | 2 | 9.5 | 0/3 | spo,ent,cur | 4.85/4.53/4.90 | 3 | 7 | 17 | 23594 |
| 4 | 2026-12-28 | dev-4 | 6 | 5 | 6 | 1.5 | 3/3 | none | 4.72/4.78/4.57 | 6 | 20 | 16 | 10926 |
| 5 | 2026-12-29 | dev-5 | 3 | 4 | 4 | 5.5 | 0/3 | spo | 4.43/4.63/4.52 | 6 | 16 | 29 | 53885 |

- Total rounds: 5
- Total persona-rounds in [5,6]: **7/15**
- Mean total |solves - 5.5| per round: **4.50**
- Total live calls / tokens this log: **79 / 107,514**
- Player fingerprint: `31ad13583b3673531b0f7b96cf075fe28607bde13e544ada24567fde75b18d46`
- Code commit: `6522e07`

## Composition & Changes

- **R1 (2026-12-25)**: After sports_fan 5/8 (in band), entertainment_fan 6/8 (in band), current_affairs_fan 5/8 (in band): Largest shift: other|H|indirect moved up (0.50 -> 0.67, n=+2/2); 4 cells updated, 0 censored.  Composition: topics={'current_affairs': 3, 'entertainment': 2, 'sports': 3} tiers={'H': 8} styles={'direct': 7, 'indirect': 1}.
  - Cells: other|B|direct: 0.45->0.45 (n=0/0), other|B|indirect: 0.25->0.25 (n=0/0), other|H|direct: 0.70->0.60 (n=14/14), other|H|indirect: 0.50->0.67 (n=2/2), own|B|direct: 0.70->0.70 (n=0/0), own|B|indirect: 0.50->0.50 (n=0/0), own|H|direct: 0.85->0.76 (n=7/7), own|H|indirect: 0.65->0.72 (n=1/1)
- **R2 (2026-12-26)**: After sports_fan 6/8 (in band), entertainment_fan 4/8 (too hard), current_affairs_fan 3/8 (too hard): Largest shift: other|H|indirect moved down (0.67 -> 0.50, n=+6/8); 8 cells updated, 0 censored. Mix vs prior round: tier-B 0->2, indirect 1->4.  Composition: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 2, 'H': 6} styles={'direct': 4, 'indirect': 4}.
  - Cells: other|B|direct: 0.45->0.30 (n=2/2), other|B|indirect: 0.25->0.33 (n=2/2), other|H|direct: 0.60->0.62 (n=6/20), other|H|indirect: 0.67->0.50 (n=6/8), own|B|direct: 0.70->0.76 (n=1/1), own|B|indirect: 0.50->0.40 (n=1/1), own|H|direct: 0.76->0.74 (n=3/10), own|H|indirect: 0.72->0.82 (n=3/4)
- **R3 (2026-12-27)**: After sports_fan 3/8 (too hard), entertainment_fan 2/8 (too hard), current_affairs_fan 2/8 (too hard): Largest shift: other|H|direct moved down (0.62 -> 0.48, n=+11/31); 5 cells updated, 4 censored. Mix vs prior round: tier-B 2->2, indirect 4->1.  Composition: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 2, 'H': 6} styles={'direct': 7, 'indirect': 1}.
  - Cells: other|B|direct: 0.30->0.26 (n=1/3), other|B|indirect: 0.33->0.25 (n=2/4), other|H|direct: 0.62->0.48 (n=11/31), other|H|indirect: 0.50->0.50 (n=0/8), own|B|direct: 0.76->0.63 (n=1/2), own|B|indirect: 0.40->0.40 (n=0/1), own|H|direct: 0.74->0.81 (n=5/15), own|H|indirect: 0.82->0.82 (n=0/4)
- **R4 (2026-12-28)**: After sports_fan 6/8 (in band), entertainment_fan 5/8 (in band), current_affairs_fan 6/8 (in band): Largest shift: other|H|direct moved up (0.48 -> 0.55, n=+10/41); 4 cells updated, 0 censored. Mix vs prior round: tier-B 2->0, indirect 1->3.  Composition: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'H': 8} styles={'direct': 5, 'indirect': 3}.
  - Cells: other|B|direct: 0.26->0.26 (n=0/3), other|B|indirect: 0.25->0.25 (n=0/4), other|H|direct: 0.48->0.55 (n=10/41), other|H|indirect: 0.50->0.56 (n=6/14), own|B|direct: 0.63->0.63 (n=0/2), own|B|indirect: 0.40->0.40 (n=0/1), own|H|direct: 0.81->0.77 (n=5/20), own|H|indirect: 0.82->0.78 (n=3/7)
- **R5 (2026-12-29)**: After sports_fan 3/8 (too hard), entertainment_fan 4/8 (too hard), current_affairs_fan 4/8 (too hard): Largest shift: other|B|direct moved down (0.26 -> 0.16, n=+4/7); 6 cells updated, 0 censored. Mix vs prior round: tier-B 0->2, indirect 3->5.  Composition: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3} tiers={'B': 2, 'H': 6} styles={'direct': 3, 'indirect': 5}.
  - Cells: other|B|direct: 0.26->0.16 (n=4/7), other|B|indirect: 0.25->0.25 (n=0/4), other|H|direct: 0.55->0.53 (n=2/43), other|H|indirect: 0.56->0.54 (n=10/24), own|B|direct: 0.63->0.72 (n=2/4), own|B|indirect: 0.40->0.40 (n=0/1), own|H|direct: 0.77->0.74 (n=1/21), own|H|indirect: 0.78->0.79 (n=5/12)
