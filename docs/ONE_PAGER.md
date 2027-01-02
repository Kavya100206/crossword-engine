# Crossword Engine — One-Page Report

**Author:** Kavya Raghavendran  
**Final creator:** `v1` (`creator_state/round_5`, learning off during finals)  
**Frozen player:** `crossword/player.py`, `THETA = 0.5`, `qwen/qwen3.8-27b`, tag `player-frozen`

## Design

The system builds daily 8-word crosswords on a 9x9 grid from one IST day of direct RSS news (`indianexpress`, `guardian`, `bbc`, `thehindu`, minimum 250 words per article). `openai/gpt-oss-20b` proposes answers from article bodies; `openai/gpt-oss-120b` writes clues from body-only passages and judges each clue against a verbatim body sentence. A deterministic grid solver enforces connectivity, topic quotas (`3` sports / `3` entertainment / `2` current affairs when feasible), one answer per article URL, and no duplicate person names.

The player (`qwen/qwen3.8-27b`) is fixed, blind, and memoryless. It sees only grid geometry, clues, and BM25 snippets from its persona corpus, with crossing-letter filtering and pre-submit re-query. After each round, v1 updates an 8-cell Beta model (`own/other x headline/body x direct/indirect`) from attempted words only, targeting 5 to 6 solves per persona (center 5.5).

A second judge vote on `gpt-oss-20b` was tested on `VAISHALI` (clue claimed *topped*, passage said *half a point behind*), failed to catch the contradiction, and was dropped.

## Baseline vs v1 (`2026-12-25` to `2026-12-29`, commit `6522e07`)

| Run | R1 | R2 | R3 | R4 | R5 | In `[5,6]` | Mean dist | Calls / Tokens |
|---|---|---|---|---|---|---:|---:|---:|
| Baseline (frozen) | 5/6/5 | 5/5/4 | 5/4/5 | 4/4/4 | 4/7/4 | **7/15** | **3.10** | 96 / 125,433 |
| **v1 (learning on)** | 5/6/5 | 6/4/3 | 3/2/2 | 6/5/6 | 3/4/4 | **7/15** | **4.50** | 79 / 107,514 |

All 10 puzzles pass `starter/check_puzzle.py` and replay offline with 0 live calls.

**v1 did not beat the baseline.** Both hit 7/15 persona-rounds in `[5,6]`, and v1 had a worse average sum `|solves - 5.5|` (4.50 vs 3.10). Because v1 mostly chose headline (`H`) and `direct` clues, several cells stayed sparse (`own|B|indirect`: 1 attempt; `own|B|direct`: 4; `other|B|indirect`: 4), and updates swung sharply after Round 2 (`3/2/2` in Round 3).

## Final Puzzle Completed So Far

`submission/final-1.json` (`2026-12-31`, frozen v1 `creator_state/round_5`) passed `starter/check_puzzle.py` with solves `8/4/6` (1/3 in `[5,6]`, dist 4.5, predicted `4.94/4.62/4.80`, 29 calls, 46,664 tokens). Manual review against source articles flagged:

- **`ANIME` (8A):** Reversed cause and effect plus unattributed *"my"*. Clue: *"2026 journey to Japan ignited my enduring passion for Japanese animation."* Article: *"my love for anime finally took me to Japan."*
- **`SHARK` (7A):** Awkward wording (*"bite of the bull that injured Pearson"* drops *"shark"*, nudging `current_affairs_fan` to guess `SCARR`).
- **`ROBINSON` (1D):** Mild compression (*"after a rain-delayed Test"* for rain delays during the innings).

`final-2` (`2027-01-01`) and `final-3` (`2027-01-02`) are not run yet. The final-run retry limit was raised from 6 total loops to 11 after `final-2` could not fill 8 words; quality rules were unchanged.

## Experiments Not Used in the Finals

Offline analysis of `logs/baseline` + `logs/dev` (211 deduplicated attempts) showed clues sharing 2+ headline words were solved more often (leave-one-day-out log loss 0.6074 vs 0.7148). Two follow-ups were tried and excluded from finals:

- **Live `v3`:** Neutral 4-cell `Beta(2,2)` model. Round 1 (`2026-12-25`) scored `3/3/2` (40 calls, 75,768 tokens, 15 swaps); Round 2 stopped on the 200,000 tokens/day cap on `gpt-oss-120b`.
- **`v3_offline`:** Built offline from 232 deduplicated attempts (`logs/baseline`, `logs/dev`, `logs/dev_v3`). One `2026-12-30` scratch test scored `5/4/3` (45 total live calls) with clue faults (`MISRI` reversed succession, `GUKESH` self-praise, `GRAVES` meta phrasing).

## Limits

Five dev rounds (15 persona-rounds) carry wide noise. BM25 snippet retrieval and confidence-first ordering differ from human play and weaken the give-up limit. A single LLM judge can miss causal reversals (`ANIME`) and contradictions (`VAISHALI`). `min_words = 250` allows shorter briefs, and the player still has pretraining knowledge.
