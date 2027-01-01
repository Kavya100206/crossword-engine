# Crossword Engine — One-Page Report (Draft)

**Author:** Kavya Raghavendran  
**Repository:** `crossword-engine` (Python 3.11+, zero heavy frameworks)  
**Frozen player:** `crossword/player.py`, `THETA = 0.5`, `qwen/qwen3.8-27b`, tag `player-frozen` (`31ad13583b3673531b0f7b96cf075fe28607bde13e544ada24567fde75b18d46`)

> Draft note: v3 5-round results, held-out `2026-12-30` results, and final `2026-12-31..2027-01-02` results are intentionally left `[TBD]` until Phase 4 and `run-final` execute. No numbers are invented.

## 1. Architecture & key choices

- **News ingestion:** Direct publisher RSS (`indianexpress`, `guardian`, `bbc`, `thehindu`), IST day filtering (`published_date == news_date`), `min_words = 250`, disk-cached with `robots.txt` compliance. Google News RSS (opaque redirects) and GDELT DOC 2.0 (429 throttling) were rejected in F1.
- **Grid engine:** Deterministic 9×9 solver placing exactly 8 connected words with topic quotas (3 sports / 3 entertainment / 2 current affairs), at most one answer per source URL, and no two answers sharing a person name.
- **Candidate & clue verification:** `openai/gpt-oss-20b` proposes answers; `openai/gpt-oss-120b` writes clues and judges them against body-only passages (never headline-only) using a verbatim full-sentence evidence gate. A second judge vote on `gpt-oss-20b` was tested on a contradiction (`VAISHALI`) and dropped after it failed to catch the error.
- **Fixed blind player:** Batched solver on `qwen/qwen3.8-27b` (`THETA = 0.5`), reading only public grid geometry, clues, and BM25-trimmed passages from its own persona corpus, with crossing-pattern hard filtering and pre-submit re-query. Frozen before any baseline or learning run.
- **Models & rate-limit discipline:** Observed Groq free tier caps at 100 RPD leaky bucket and 8,000 TPM per model; every LLM call and fetch is disk-cached, and all live runs require `--yes` after printing estimates.

## 2. What failed in v1 (official baseline vs v1 `run-dev`, commit `6522e07`)

Both suites ran on `2026-12-25..29` with the identical frozen player and passed `starter/check_puzzle.py` 5/5 (and replayed offline 5/5 identically with `live_calls = 0`).

| Run | R1 | R2 | R3 | R4 | R5 | In `[5,6]` | Mean sum `\|solves - 5.5\|` |
|---|---|---|---|---|---|---:|---:|
| Baseline (learning off) | 5/6/5 | 5/5/4 | 5/4/5 | 4/4/4 | 4/7/4 | **7/15** | **3.10** |
| v1 `run-dev` (8-cell learning on) | 5/6/5 | 6/4/3 | 3/2/2 | 6/5/6 | 3/4/4 | **7/15** | **4.50** |

**Verdict:** v1 did **not** improve over the frozen baseline. The 8-cell `(own/other × H/B × direct/indirect)` model split 120 persona-word attempts thinly across 8 cells while mostly picking `H` and `direct`, leaving several cells with few or zero observations (e.g., `other|B|indirect` `n=4`, `own|B|direct` `n=4`, `own|B|indirect` `n=1`).

## 3. Phase 1 offline finding: headline anchor words

We defined `anchor` as the number of content words shared by a clue and its source headline (stopwords and the answer excluded): `low` (0–1) vs `high` (2+). Across deduplicated attempted outcomes from `logs/baseline` and `logs/dev` (`235 -> 211` rows):

- Empirical solve rates: `own|low` **0.625** (`n=40`), `own|high` **0.833** (`n=30`), `other|low` **0.282** (`n=78`), `other|high` **0.746** (`n=63`).
- Exact anchor counts rose then dropped when clues over-copied headlines: `0: 0.328 (n=58)`, `1: 0.467 (n=60)`, `2: 0.889 (n=45)`, `3: 0.786 (n=28)`, `4: 0.556 (n=18)`, `6: 0.000 (n=2)`.
- Leave-one-day-out log loss (5 folds, lower is better):
  - 8-cell `DEFAULT` priors: **0.7148** (Brier `0.2580`)
  - 8-cell `Beta(1,1)`: **0.7203** (Brier `0.2608`)
  - 2-cell `own/other` control (`Beta(1,1)`): **0.6742**
  - 4-cell `own/other × tier` control (`Beta(1,1)`): **0.6849**
  - 4-cell `own/other × anchor` (`Beta(1,1)`): **0.6074** (Brier `0.2069`) — beat 8-cell `DEFAULT` on **5/5 days** (`-0.1074`, `z = -3.40`)
  - 4-cell `own/other × anchor` (`Beta(2,2)`): **0.6064** (Brier `0.2068`)

Caveat: per-word `style` was not saved in puzzle JSON (greedy reconstruction disagreed with logged `indirect` counts on 5/10 rounds), so the style-free controls (`2-cell`, `4-cell tier`) are the cleanest baseline comparison. Because `anchor` was discovered on the dev days, unseen `2026-12-30` is the real out-of-sample test.

## 4. v3 creator design & safety gates

- **4-cell neutral model:** `own|low`, `own|high`, `other|low`, `other|high`, all initialized to **`Beta(2,2)`** (mean `0.50`, no warm start from old logs).
- **Steering & exploration:** Each round picks a layout and high/low mix minimizing sum `|expected_solves - 5.5|` across the 3 personas, keeping at least 2 `low` and 2 `high` clues so both levels remain measured.
- **Hard clue & anchor checks:** Low = 0–1 shared words, high = 2–3 shared words; rejects `4+` shared words and `>3` consecutive words copied from the headline; retry once with feedback, then swap the word. Rejects generic answers (`SPORTS`, `SEASON`, `BEST`, `TRENDS`, etc.), standalone titles (`SHEIKH`, etc.), meta words (`passage`, `narrator`, `mentioned`), and mismatched `first name`/`surname` labels.
- **Safe reruns:** `--fresh` stages all outputs in a temp directory and promotes only after all rounds pass, so failed runs never overwrite committed logs. `v1` and `baseline` remain reproducible offline.

## 5. Results — v3, held-out, and final

- **v3 5-round dev run (`2026-12-25..29`, `logs/improvement_log_v3.md`):** `[TBD]`
  - Persona-rounds in `[5,6]`: `[TBD] / 15` | Mean sum `|solves - 5.5|`: `[TBD]`
- **Held-out comparison (`2026-12-30`, same candidate pool, `logs/heldout_v3/report.md`):** `[TBD]`
  - `round_0`: `[TBD]` | Learned `round_5`: `[TBD]`
- **Final unseen days (`2026-12-31`, `2027-01-01`, `2027-01-02`, `submission/final-1..3.json`):** `[TBD]`
- **Did v3 improve over baseline and `round_0`?** `[TBD]`

## 6. Honest limitations

1. **Small sample size:** 5 dev rounds (15 persona-rounds, ~120 word slots) and 1 held-out day leave wide variance; noise alone can flip several solves.
2. **Feature discovered on dev days:** `anchor` was found by inspecting `logs/baseline` and `logs/dev`; its true generalization can only be judged on `2026-12-30` and the final unseen days.
3. **Player differs from a human solver:** The player relies on BM25 passage retrieval far more than a real person would, and its confidence-first attempt ordering weakens the give-up limit compared with human play.
4. **LLM judge and data limits:** A single LLM judge can miss subtle contradictions (`VAISHALI`). `min_words = 250` allows shorter briefs, and the player model still carries pretraining world knowledge beyond its corpus.
