# F2 Grid Engine Benchmark on Real Dev-Day Pools

Code-only extraction (capitalised tokens + frequent words, 3-9 letters, balanced across sports/entertainment/current_affairs, `min_words=250`, no LLM).
Target: find at least 15 distinct valid 9x9 8-word layouts in under 10s (every layout verified with `starter/check_puzzle.py`).
Trials: 5 dev days x 5 seeds = 25 runs per row.

| Pool size | Quotas | Success (>=15 in <10s) | Mean layouts | Min layouts | Mean time (s) | Max time (s) | Mean word len |
|---:|---|---:|---:|---:|---:|---:|---:|
| 30 | none | 25/25 (100%) | 15.0 | 15 | 0.02 | 0.04 | 5.59 |
| 30 | 3/3/2 | 25/25 (100%) | 15.0 | 15 | 0.02 | 0.04 | 5.59 |
| 45 | none | 25/25 (100%) | 15.0 | 15 | 0.03 | 0.05 | 5.69 |
| 45 | 3/3/2 | 25/25 (100%) | 15.0 | 15 | 0.03 | 0.06 | 5.69 |
| 60 | none | 25/25 (100%) | 15.0 | 15 | 0.03 | 0.07 | 5.69 |
| 60 | 3/3/2 | 25/25 (100%) | 15.0 | 15 | 0.03 | 0.05 | 5.69 |

Length distribution across 60-word dev-day pools (300 words total): 3:22, 4:59, 5:71, 6:58, 7:35, 8:37, 9:18
