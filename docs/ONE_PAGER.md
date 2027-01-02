# Crossword Engine — One-Page Report

**Author:** Kavya Raghavendran  
**Final creator:** `v1` (`creator_state/round_5`, learning off during finals)  
**Frozen player:** `crossword/player.py`, `THETA = 0.5`, `qwen/qwen3.8-27b`, tag `player-frozen`

## Design

The system builds daily 8-word crosswords on a 9x9 grid from one IST day of direct RSS news (`indianexpress`, `guardian`, `bbc`, `thehindu`, minimum 250 words per article). `openai/gpt-oss-20b` proposes answers from article bodies; `openai/gpt-oss-120b` writes clues from body-only passages and judges each clue against a verbatim body sentence. A deterministic grid solver enforces connectivity, topic quotas (`3` sports / `3` entertainment / `2` current affairs when feasible), one answer per article URL, and no duplicate person names.

The player (`qwen/qwen3.8-27b`) is fixed, blind, and memoryless. It sees only grid geometry, clues, and headlines plus BM25-trimmed passages — **not full own-topic articles as the assignment describes** — with crossing-letter filtering and pre-submit re-query. After each round, v1 updates an 8-cell Beta model (`own/other x headline/body x direct/indirect`) from attempted words only, targeting 5 to 6 solves per persona (center 5.5).

A second judge vote on `gpt-oss-20b` was tested on `VAISHALI` (clue claimed *topped*, passage said *half a point behind*), failed to catch the contradiction, and was dropped.

## Baseline vs v1 (`2026-12-25` to `2026-12-29`, commit `6522e07`)

| Run | R1 | R2 | R3 | R4 | R5 | In `[5,6]` | Mean dist | Calls / Tokens |
|---|---|---|---|---|---|---:|---:|---:|
| Baseline (frozen) | 5/6/5 | 5/5/4 | 5/4/5 | 4/4/4 | 4/7/4 | **7/15** | **3.10** | 96 / 125,433 |
| **v1 (learning on)** | 5/6/5 | 6/4/3 | 3/2/2 | 6/5/6 | 3/4/4 | **7/15** | **4.50** | 79 / 107,514 |

All 10 puzzles pass `starter/check_puzzle.py` and replay offline with 0 live calls. **v1 did not beat the baseline.** Both hit 7/15 persona-rounds in `[5,6]`, and v1 had a worse mean sum `|solves - 5.5|` (4.50 vs 3.10). Because v1 mostly chose headline (`H`) and `direct` clues, several cells stayed sparse (`own|B|indirect`: 1; `own|B|direct`: 4; `other|B|indirect`: 4), and Round 3 swung sharply to `3/2/2`.

## Final Puzzles (`v1`, `creator_state/round_5`)

Both completed puzzles pass `starter/check_puzzle.py` (retry limit raised from 6 to 11 total loops for `final-2`; quality rules unchanged):

- **`final-1.json` (`2026-12-31`):** solves **`8/4/6`** (1/3 in `[5,6]`, dist 4.5, predicted `4.94/4.62/4.80`, 29 calls, 46,664 tokens).
- **`final-2.json` (`2027-01-01`):** solves **`6/6/6`** (3/3 in `[5,6]`, dist 1.5, predicted `4.80/4.96/4.83`, 30 calls, 39,859 tokens, 11 loops, 33 rejections).
- **`final-3.json` (`2027-01-02`):** pending day completion (`00:30 IST` on 3 Jan) and quota refill.

Manual audit flagged these clue faults (JSONs left unedited):

- **`ANIME` (`final-1`, 8A):** Reversed cause and effect plus unattributed *"my"* (*"journey to Japan ignited my enduring passion"* vs article *"my love for anime finally took me to Japan"*).
- **`SHARK` (`final-1`, 7A):** Awkward wording (*"bite of the bull that injured Pearson"* drops *"shark"*, nudging `current_affairs_fan` to guess `SCARR`).
- **`LIBERIA` (`final-1`, 5D):** Asks for a court (*"Court in West Africa..."*), answer is a country.
- **`VOZINHA` (`final-2`, 7A):** Nickname labelled *"surname"* (*"born as Josimar José Évora Dias... earned the nickname Vozinha"*).

## Unused Experiments

Offline analysis of `logs/baseline` + `logs/dev` (211 deduplicated attempts) showed clues sharing 2+ headline words were solved more often (log loss 0.6074 vs 0.7148). Two follow-ups were excluded from finals: live **`v3`** (R1 `3/3/2`, 40 calls, halted on 200k TPD cap) and **`v3_offline`** (232 deduplicated attempts; `2026-12-30` test `5/4/3` with clue errors on `MISRI`, `GUKESH`, `GRAVES`).

## Limits

Five dev rounds (15 persona-rounds) carry wide noise. The player reads headlines and trimmed passages rather than full own-topic articles, and confidence-first ordering weakens the give-up limit versus human play. A single LLM judge can miss causal reversals (`ANIME`) and contradictions (`VAISHALI`). `min_words = 250` allows shorter briefs, and the player carries pretraining knowledge.
