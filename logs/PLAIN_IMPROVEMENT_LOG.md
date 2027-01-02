# Plain-Language Improvement Log

Generated programmatically from the real JSON logs (`logs/baseline_log.json`, `logs/improvement_log.json`, `logs/improvement_log_v3.json`, `creator_state/v3_offline/build_summary.json`, `logs/final_log.json`) and the scratch `v3_offline` `2026-12-30` test log.

## Headline

- **Baseline vs v1 (v1 is used for the finals):** Both ran on `2026-12-25..29` with the identical frozen player (`qwen/qwen3.8-27b`, `THETA = 0.5`, commit `6522e07`).
  - Baseline (learning off, `round_0`): **7/15** persona-rounds in `[5,6]`, mean sum `|solves - 5.5|` = **3.10** (96 live calls / 125,433 tokens).
  - **v1** (8-cell learning on, `round_0..5`): **7/15** persona-rounds in `[5,6]`, mean sum `|solves - 5.5|` = **4.50** (79 live calls / 107,514 tokens).
  - **Honest verdict:** v1 did **not** beat the frozen baseline (same `7/15` in `[5,6]`, worse average distance from target `5.5`).
- **Experiments NOT used in the finals:** `v3` (live 4-cell anchor run, halted in Round 2 on TPD) and `v3_offline` (built offline from logged plays, tested on `2026-12-30` only) are documented separately below and are **not** used in the final submission.

## 1. Baseline vs v1 — Round by Round (`2026-12-25..29`)

| Round | Date | Baseline (spo/ent/ca) | Base in `[5,6]` | Base dist | v1 (spo/ent/ca) | v1 in `[5,6]` | v1 dist |
|---:|---|---|---:|---:|---|---:|---:|
| 1 | 2026-12-25 | 5/6/5 | 3/3 | 1.5 | 5/6/5 | 3/3 | 1.5 |
| 2 | 2026-12-26 | 5/5/4 | 2/3 | 2.5 | 6/4/3 | 1/3 | 4.5 |
| 3 | 2026-12-27 | 5/4/5 | 2/3 | 2.5 | 3/2/2 | 0/3 | 9.5 |
| 4 | 2026-12-28 | 4/4/4 | 0/3 | 4.5 | 6/5/6 | 3/3 | 1.5 |
| 5 | 2026-12-29 | 4/7/4 | 0/3 | 4.5 | 3/4/4 | 0/3 | 5.5 |

### What v1 changed each round (plain language)

- **Round 1 (2026-12-25):** After sports_fan 5/8 (in band), entertainment_fan 6/8 (in band), current_affairs_fan 5/8 (in band): Largest shift: other|H|indirect moved up (0.50 -> 0.67, n=+2/2); 4 cells updated, 0 censored. (mix: topics={'current_affairs': 3, 'entertainment': 2, 'sports': 3}, tiers={'H': 8}, styles={'direct': 7, 'indirect': 1}; calls=0, tokens=0).
- **Round 2 (2026-12-26):** After sports_fan 6/8 (in band), entertainment_fan 4/8 (too hard), current_affairs_fan 3/8 (too hard): Largest shift: other|H|indirect moved down (0.67 -> 0.50, n=+6/8); 8 cells updated, 0 censored. Mix vs prior round: tier-B 0->2, indirect 1->4. (mix: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3}, tiers={'B': 2, 'H': 6}, styles={'direct': 4, 'indirect': 4}; calls=17, tokens=19,109).
- **Round 3 (2026-12-27):** After sports_fan 3/8 (too hard), entertainment_fan 2/8 (too hard), current_affairs_fan 2/8 (too hard): Largest shift: other|H|direct moved down (0.62 -> 0.48, n=+11/31); 5 cells updated, 4 censored. Mix vs prior round: tier-B 2->2, indirect 4->1. (mix: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3}, tiers={'B': 2, 'H': 6}, styles={'direct': 7, 'indirect': 1}; calls=17, tokens=23,594).
- **Round 4 (2026-12-28):** After sports_fan 6/8 (in band), entertainment_fan 5/8 (in band), current_affairs_fan 6/8 (in band): Largest shift: other|H|direct moved up (0.48 -> 0.55, n=+10/41); 4 cells updated, 0 censored. Mix vs prior round: tier-B 2->0, indirect 1->3. (mix: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3}, tiers={'H': 8}, styles={'direct': 5, 'indirect': 3}; calls=16, tokens=10,926).
- **Round 5 (2026-12-29):** After sports_fan 3/8 (too hard), entertainment_fan 4/8 (too hard), current_affairs_fan 4/8 (too hard): Largest shift: other|B|direct moved down (0.26 -> 0.16, n=+4/7); 6 cells updated, 0 censored. Mix vs prior round: tier-B 0->2, indirect 3->5. (mix: topics={'current_affairs': 2, 'entertainment': 3, 'sports': 3}, tiers={'B': 2, 'H': 6}, styles={'direct': 3, 'indirect': 5}; calls=29, tokens=53,885).

Round 1 of v1 matched baseline Round 1 identically (`0` live calls, cached from `round_0`). After Round 2 missed below target (`6/4/3`), v1 shifted `other|*` cells downward; Round 3 swung sharply too hard (`3/2/2`, all three personas gave up); Round 4 rebounded (`6/5/6`, `3/3` in band); Round 5 fell back to `3/4/4` (`0/3` in band) with `5` indirect clues and `2` tier-B words. Because the creator mostly picked `H` and `direct`, several cells ended with very few attempts (`own|B|indirect`: 1; `own|B|direct`: 4; `other|B|indirect`: 4).

## 2. Final Run Completed So Far (`v1`, `creator_state/round_5`)

- **`final-1` (2026-12-31):** solves **`8/4/6`** (`1/3` in `[5,6]`, sum dist `4.5`, predicted `4.94/4.62/4.80`, `29` live calls / `46,664` tokens, commit `cf3663a`). Passes `starter/check_puzzle.py`.
- Manual article audit of `final-1` (`2026-12-31`) flagged two notable clue faults (left unedited): **`ANIME`** reversed cause and effect (*"2026 journey to Japan ignited my enduring passion"* vs article *"my love for anime finally took me to Japan"*) and used unattributed first-person *"my"*; **`SHARK`** wrote *"bite of the bull that injured Pearson"* (dropping *"shark"* so it reads like a bull and nudged `current_affairs_fan` to guess `SCARR`). **`ROBINSON`** slightly compressed rain delays during the innings into *"after a rain-delayed Test"*.
- `final-2` (`2027-01-01`) and `final-3` (`2027-01-02`) are not run yet.

## 3. Experiments NOT Used in the Finals

### 3a. Live `v3` — 4-cell headline-anchor loop (EXPERIMENT, NOT USED IN FINALS)

After seeing v1, an offline leave-one-day-out check found clues sharing `2+` content words with their source headline had higher solve rates than clues sharing `0-1` (log loss `0.6074` vs 8-cell `0.7148`). We built a neutral `Beta(2,2)` 4-cell model (`own/other x anchor low/high`) and started a live 5-round run (`commit a35b858`).

- **v3 Round 1 (2026-12-25):** Mean solves 2.67/8 (spo=3, ent=3, ca=2). Largest shift: own|low moved up 0.50->0.80 (n=+6/6); 3 censored. Below target 5-6, so next round favors more high-anchor clues (min 2 low kept). Mix requested={'high': 4, 'low': 4}, actual={'high': 2, 'low': 6}. Cost: `40` calls / `75,768` tokens (`7` loops, `15` swaps).
- Round 2 halted on Groq `openai/gpt-oss-120b` daily token limit (`198,251 / 200,000` TPD) because strict anchor matching caused repeated clue rewrites and word swaps. Live `v3` was left incomplete and is **not** used in the finals.

### 3b. `v3_offline` — learned by code from logged plays (EXPERIMENT, NOT USED IN FINALS)

- Built with zero LLM calls from deduplicated plays in `logs/baseline`, `logs/dev`, and `logs/dev_v3` (`raw=256`, `deduped=232`, `duplicates_removed=24`, `prior=Beta(2,2)`, `min_low=1`):
  - `own|low`: `n=46`, solved `31` (emp `0.6739`), `Beta(33,17)`, posterior mean **`0.66`**.
  - `own|high`: `n=32`, solved `25` (emp `0.7812`), `Beta(27,9)`, posterior mean **`0.75`**.
  - `other|low`: `n=89`, solved `24` (emp `0.2697`), `Beta(26,67)`, posterior mean **`0.2796`**.
  - `other|high`: `n=65`, solved `47` (emp `0.7231`), `Beta(49,20)`, posterior mean **`0.7101`**.
- **One scratch test puzzle (`2026-12-30`, commit `cf3663a`):** solves **`5/4/3`** (`1/3` in `[5,6]`, sum dist `4.5`, requested `7H/1L`, actual `8H/0L`, `7` loops, `19` swaps; `45` total live calls: `gpt-oss-20b=7`, `gpt-oss-120b=26`, `qwen3.8-27b=12`).
- Several clues in that test puzzle were flawed (`MISRI` reversed Kapoor/Misri succession, `GUKESH` had Javokhir praising Sindarov, `GRAVES` said *"in the headlines"*, `ENGLAND` repeated *"former"*). **`v1`** was chosen for the finals instead.
