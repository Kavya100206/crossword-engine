# Crossword Engine — One-Page Report

**Author:** Kavya Raghavendran  
**Final creator:** `v1` (`creator_state/round_5`, learning off during finals)  
**Frozen player:** `crossword/player.py`, `THETA = 0.5`, `qwen/qwen3.8-27b`, tag `player-frozen`

> **Result:** v1 did not beat the untrained creator (7/15 each; distance 4.50 vs 3.10, lower is better). Likely causes, not proven: direct/indirect style is never verified, the data is too thin to separate similar cells, and the model ignores clue-headline overlap. Next: enforce and learn overlap.

## Design

The system builds daily 8-word crosswords on a 9x9 grid from one IST day of direct RSS news (`indianexpress`, `guardian`, `bbc`, `thehindu`, minimum 250 words per article). `openai/gpt-oss-20b` proposes answers from article bodies; `openai/gpt-oss-120b` writes clues from body-only passages and judges each clue against a verbatim body sentence. A deterministic grid solver enforces connectivity, topic quotas (`3` sports / `3` entertainment / `2` current affairs when feasible), one answer per article URL, and no duplicate person names.

The player (`qwen/qwen3.8-27b`) is fixed, blind, and memoryless, with crossing-letter filtering and pre-submit re-query. After each round, v1 updates an 8-cell Beta model (`own/other x headline/body x direct/indirect`) from attempted words only, targeting 5 to 6 solves per persona (center 5.5).

A second judge vote on `gpt-oss-20b` was tested on `VAISHALI` (clue claimed *topped*, passage said *half a point behind*), failed to catch the contradiction, and was dropped.

## Baseline vs v1 (`2026-12-25` to `2026-12-29`, commit `6522e07`)

Scores are sports / entertainment / current affairs. Distance is the sum of |solves − 5.5| over each round's three readers, averaged over rounds.

| Run | R1 | R2 | R3 | R4 | R5 | In `[5,6]` | Mean dist | Calls / Tokens |
|---|---|---|---|---|---|---:|---:|---:|
| Baseline (frozen) | 5/6/5 | 5/5/4 | 5/4/5 | 4/4/4 | 4/7/4 | **7/15** | **3.10** | 96 / 125,433 |
| **v1 (learning on)** | 5/6/5 | 6/4/3 | 3/2/2 | 6/5/6 | 3/4/4 | **7/15** | **4.50** | 79 / 107,514 |

All 10 puzzles pass `starter/check_puzzle.py` and replay offline with the data bundle at 0 live calls. Because v1 mostly chose headline (`H`) and `direct` clues, several cells stayed sparse (`own|B|indirect`: 1; `own|B|direct`: 4; `other|B|indirect`: 4), and Round 3 swung sharply to `3/2/2`.

## Final Puzzles (`v1`, `creator_state/round_5`)

Both completed puzzles pass `starter/check_puzzle.py` (retry limit raised from 6 to 11 total loops for `final-2`; quality rules unchanged):

- **`final-1.json` (`2026-12-31`):** solves **`8/4/6`** (1/3 in `[5,6]`, dist 4.5, predicted `4.94/4.62/4.80`, 29 calls, 46,664 tokens).
- **`final-2.json` (`2027-01-01`):** solves **`6/6/6`** (3/3 in `[5,6]`, dist 1.5, predicted `4.80/4.96/4.83`, 30 calls, 39,859 tokens, 11 loops, 33 rejections).
- **`final-3.json` (`2027-01-02`):** pending (`snapshot 2027-01-02` unlocks after `00:30 IST` on 3 Jan).

Manual audit flagged four clue faults (JSONs left unedited): `ANIME` (`final-1`, 8A: reversed cause/effect plus unattributed *"my"*), `SHARK` (`final-1`, 7A: *"bite of the bull"* drops *"shark"*, nudging `SCARR`), `LIBERIA` (`final-1`, 5D: asks for a court, answer is a country), and `VOZINHA` (`final-2`, 7A: nickname labelled *"surname"*).

## Unused Experiments

v3 experiments using headline overlap were incomplete and not used in the finals.

## Limitations

- **Groq free-tier limits:** 100 RPD and 8,000 TPM per model (200,000 TPD on `gpt-oss-120b`) limited testing and stopped `v3` after Round 1.
- **Small sample:** Eight words per puzzle across changing daily news swing widely (`baseline` `4-7`, `v1` `2-6`, `final-1` `4-8`).
- **Deviates from the assignment:** Player gets headlines for other topics and top-2 65-word own-topic passages (`crossword/player.py`), not full articles.
- **Unlike a human:** BM25 retrieval and confidence-first ordering differ from human play and weaken the give-up limit.
- **Judge gaps:** Missed reversed meaning (`ANIME`), wrong answer type (`LIBERIA`), wrong name label (`VOZINHA`), and a contradiction (`VAISHALI`).
- **Replay bundle:** Offline replay needs `data/dev_replay_bundle.tar.gz` (896K, sent privately, not committed).
