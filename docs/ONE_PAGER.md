# Crossword Engine — One-Page Report

**Author:** Kavya Raghavendran  
**Repository:** `crossword-engine` (Python 3.11+, zero heavy frameworks)  
**Final creator used:** **`v1`** (`creator_state/round_5`, learning off during finals)  
**Frozen player:** `crossword/player.py`, `THETA = 0.5`, `qwen/qwen3.8-27b`, tag `player-frozen` (`31ad13583b3673531b0f7b96cf075fe28607bde13e544ada24567fde75b18d46`)

## 1. Architecture & key choices

- **News ingestion:** Direct publisher RSS (`indianexpress`, `guardian`, `bbc`, `thehindu`), IST day filtering (`published_date == news_date`), `min_words = 250`, disk-cached with `robots.txt` compliance. Google News RSS (opaque redirects) and GDELT DOC 2.0 (429 throttling) were rejected early.
- **Grid engine:** Deterministic 9×9 solver placing exactly 8 connected words with topic quotas (`3` sports / `3` entertainment / `2` current affairs when feasible), at most one answer per source URL, and no two answers sharing a person name.
- **Candidate & clue verification:** `openai/gpt-oss-20b` proposes answers; `openai/gpt-oss-120b` writes clues and judges them against body-only passages (never headline-only) using a verbatim full-sentence evidence gate. A second judge vote on `gpt-oss-20b` failed to catch the `VAISHALI` contradiction (`topped` vs `half a point behind`) and was dropped.
- **Fixed blind player:** Batched solver on `qwen/qwen3.8-27b` (`THETA = 0.5`), reading only public grid geometry, clues, and BM25-trimmed passages from its own persona corpus, with crossing-pattern hard filtering and pre-submit re-query. Frozen before baseline and dev runs.
- **Rate-limit discipline:** Groq free tier caps observed at `100` RPD leaky bucket and `8,000` TPM per model (`200,000` TPD on `gpt-oss-120b`); every LLM call and fetch is disk-cached, and live commands require `--yes` after printing estimates.

## 2. Dev results — Baseline vs `v1` (commit `6522e07`)

Both 5-round suites ran on `2026-12-25..29` with the identical frozen player, passed `starter/check_puzzle.py` `5/5`, and replay identically offline (`live_calls = 0`).

| Run | R1 | R2 | R3 | R4 | R5 | In `[5,6]` | Mean sum `\|solves - 5.5\|` | Calls / Tokens |
|---|---|---|---|---|---|---:|---:|---:|
| Baseline (learning off) | 5/6/5 | 5/5/4 | 5/4/5 | 4/4/4 | 4/7/4 | **7/15** | **3.10** | 96 / 125,433 |
| **`v1` `run-dev` (learning on)** | 5/6/5 | 6/4/3 | 3/2/2 | 6/5/6 | 3/4/4 | **7/15** | **4.50** | 79 / 107,514 |

**Honest verdict:** **`v1` did NOT beat the frozen baseline.** Both scored `7/15` persona-rounds in `[5,6]`, and `v1` had a worse mean distance from `5.5` (`4.50` vs `3.10`). The 8-cell `(own/other × H/B × direct/indirect)` model mostly picked `H` and `direct`, leaving sparse cells (`own|B|indirect`: 1 attempt; `own|B|direct`: 4; `other|B|indirect`: 4) and swinging sharply after Round 2 (`3/2/2` in Round 3).

## 3. Final puzzle completed so far (`v1`, `creator_state/round_5`)

- **`submission/final-1.json` (`2026-12-31`, commit `cf3663a`):** `PASS` on `starter/check_puzzle.py`.
  - Solves: `sports_fan` **8/8** (`gave_up=False`), `entertainment_fan` **4/8** (`gave_up=True`), `current_affairs_fan` **6/8** (`gave_up=False`) — **`1/3`** in `[5,6]`, sum `|dist-5.5|` = **`4.5`** (predicted `4.94 / 4.62 / 4.80`), `29` calls / `46,664` tokens (`3` judge loops, `5` rejections).
- **Known clue faults in `final-1` (flagged during manual audit, JSON left unedited):**
  - **`ANIME` (8A):** **Backwards cause/effect + unattributed `"my"`** — clue says *"2026 journey to Japan ignited my enduring passion for Japanese animation"*, while the article says *"my love for anime finally took me to Japan"*.
  - **`SHARK` (7A):** **Awkward phrasing** — clue says *"Jagged white line marks the bite of the bull that injured Pearson"*, dropping *"shark"* so it reads like a bull bit him and nudged `current_affairs_fan` to guess `SCARR`.
  - **`ROBINSON` (1D):** minor wording compression (*"after a rain-delayed Test"* for rain delays during the innings).
- **`final-2` (`2027-01-01`)** and **`final-3` (`2027-01-02`)**: not run yet (snapshots exist for `2026-12-31` [101 articles] and `2027-01-01` [100 articles]; `2027-01-02` snapshot due after `00:30 IST` on 3 Jan).

## 4. Follow-up experiments (NOT used in the finals)

- **Offline headline-anchor finding:** Across deduplicated `logs/baseline` + `logs/dev` attempts (`235 → 211`), sharing `2+` content words with the source headline had much higher solve rates (`own|low` `0.625`, `own|high` `0.833`, `other|low` `0.282`, `other|high` `0.746`); leave-one-day-out log loss dropped from `0.7148` (8-cell `DEFAULT`) to `0.6074` (4-cell `Beta(1,1)`).
- **Live `v3` (halted, NOT used in finals):** Neutral `Beta(2,2)` 4-cell run on `2026-12-25` finished `spo=3, ent=3, ca=2` (`0/3` in `[5,6]`, `req=4L/4H`, `act=6L/2H`, **`40` calls / `75,768` tok**, `7` loops, `15` swaps) before Round 2 hit the `200k` TPD cap on `gpt-oss-120b`.
- **`v3_offline` (scratch test only, NOT used in finals):** Built with zero LLM calls from deduplicated plays in `logs/baseline`, `logs/dev`, and `logs/dev_v3` (`raw=256`, `deduped=232`, `Beta(2,2)` prior, `min_low=1`). On one unseen `2026-12-30` scratch puzzle: solves `spo=5, ent=4, ca=3` (`1/3` in `[5,6]`, sum dist `4.5`, `req=7H/1L`, `act=8H/0L`, `45` total live calls across pool+creator+player), with clue errors (`MISRI` reversed succession, `GUKESH` self-praise, `GRAVES` meta phrasing, `ENGLAND` repeated *"former"*). We chose **`v1`** for the finals.

## 5. Honest limitations

1. **Small sample size:** 5 dev rounds (`15` persona-rounds) leave wide variance; noise alone can swing several solves.
2. **Feature discovery risk:** Headline `anchor` was discovered on the dev days, so dev log-loss gains can overstate out-of-sample accuracy.
3. **Player ≠ human:** BM25 passage retrieval and confidence-first attempt ordering weaken the give-up limit relative to a real solver.
4. **Single LLM judge & short briefs:** An LLM judge can miss causal reversals (`ANIME`) and factual contradictions (`VAISHALI`). `min_words = 250` allows shorter articles, and the player carries pretraining knowledge beyond its corpus.
