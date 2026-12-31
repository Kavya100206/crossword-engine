# F6 Example State Diff (dry-run on baseline R1 assuming direct labels; round_0 untouched)

- Plain summary: After sports_fan 7/8 (too easy), entertainment_fan 7/8 (too easy), current_affairs_fan 6/8 (in band): Largest shift: other|B|direct moved up (0.45 -> 0.63, n=+2/2); 4 cells updated, 0 censored.
- Calibration error: {'sports_fan': 1.664, 'entertainment_fan': 1.562, 'current_affairs_fan': 0.812}
- Censored outcomes: 0

| Cell | Before | After | Delta | Obs added | Total obs |
|---|---:|---:|---:|---:|---:|
| `other|B|direct` | 0.4500 | 0.6333 | +0.1833 | 2 | 2 |
| `other|B|indirect` | 0.2500 | 0.2500 | +0.0000 | 0 | 0 |
| `other|H|direct` | 0.7000 | 0.7111 | +0.0111 | 14 | 14 |
| `other|H|indirect` | 0.5000 | 0.5000 | +0.0000 | 0 | 0 |
| `own|B|direct` | 0.7000 | 0.7600 | +0.0600 | 1 | 1 |
| `own|B|indirect` | 0.5000 | 0.5000 | +0.0000 | 0 | 0 |
| `own|H|direct` | 0.8500 | 0.9455 | +0.0955 | 7 | 7 |
| `own|H|indirect` | 0.6500 | 0.6500 | +0.0000 | 0 | 0 |
