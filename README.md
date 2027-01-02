# Crossword Engine

Daily news crossword generator and fixed solver agent built with Python 3.11 and Groq models.
A creator selects words from one IST day of news, verifies every clue against its article, and updates a difficulty model from play results.

## How it works

- **News:** Fetches articles from direct RSS feeds (`indianexpress`, `guardian`, `bbc`, `thehindu`), filtered to one IST day with at least 250 words per article.
- **Creator:** `openai/gpt-oss-20b` proposes answers from article bodies; `openai/gpt-oss-120b` writes clues from body-only passages.
- **Grid:** A deterministic 9x9 solver places 8 connected words across sports, entertainment, and current affairs (at most one answer per article URL and no duplicate person names).
- **Checks:** Deterministic rules reject bad lengths, leaked answers, stale words without dates, and invalid name fragments. A single judge call on `openai/gpt-oss-120b` requires a verbatim body sentence supporting the clue.
- **Player:** A fixed, blind, memoryless solver on `qwen/qwen3.8-27b` (`THETA = 0.5`). It receives only grid geometry, clues, and BM25-retrieved snippets from its own persona corpus (`sports_fan`, `entertainment_fan`, `current_affairs_fan`).
- **Learning loop:** After each round, the creator updates an 8-cell Beta model (`own/other x headline/body x direct/indirect`) from attempted words only, targeting 5 to 6 solves per persona (center 5.5).

```mermaid
flowchart LR
    A["RSS news (1 IST day)"] --> B["Answer proposals (gpt-oss-20b)"]
    B --> C["9x9 grid (8 words)"]
    C --> D["Clues and judge (gpt-oss-120b)"]
    D --> E["Fixed player (qwen3.8-27b)"]
    E --> F["Beta model update"]
    F --> C
```

The player fingerprint is frozen in `player_fingerprint.txt` and tagged `player-frozen`. `tests/test_player_freeze.py` fails if player code or settings change.

## Results

Both 5-round runs used the same dev days (`2026-12-25` to `2026-12-29`), the same frozen player, and commit `6522e07`. All 10 puzzles pass `starter/check_puzzle.py`.

| Round | Date | Baseline (spo/ent/ca) | Base in `[5,6]` | Base dist | v1 (spo/ent/ca) | v1 in `[5,6]` | v1 dist |
|---:|---|---|---:|---:|---|---:|---:|
| 1 | 2026-12-25 | 5/6/5 | 3/3 | 1.5 | 5/6/5 | 3/3 | 1.5 |
| 2 | 2026-12-26 | 5/5/4 | 2/3 | 2.5 | 6/4/3 | 1/3 | 4.5 |
| 3 | 2026-12-27 | 5/4/5 | 2/3 | 2.5 | 3/2/2 | 0/3 | 9.5 |
| 4 | 2026-12-28 | 4/4/4 | 0/3 | 4.5 | 6/5/6 | 3/3 | 1.5 |
| 5 | 2026-12-29 | 4/7/4 | 0/3 | 4.5 | 3/4/4 | 0/3 | 5.5 |
| **Total / Mean** | | | **7/15** | **3.10** | | **7/15** | **4.50** |

`dist` is the sum of `|solves - 5.5|` across the three personas (lower is better). Baseline used 96 live calls and 125,433 tokens; v1 used 79 live calls and 107,514 tokens.

**v1 did not beat the baseline.** Both put 7 of 15 persona-rounds inside 5 to 6 solves, and v1 had a higher average distance from 5.5 (4.50 vs 3.10).

Completed final puzzle so far: `submission/final-1.json` (`2026-12-31`, frozen v1 `creator_state/round_5`) passed `starter/check_puzzle.py` with solves `8/4/6` (1/3 in `[5,6]`, dist 4.5, 29 calls, 46,664 tokens). See `docs/ONE_PAGER.md` for full details and flagged clue issues.

## Quick start

Install dependencies with Python 3.11:

```zsh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Set your Groq key in `.env` (copy from `.env.example`, never commit `.env`):

```zsh
cp .env.example .env
```

Run the 5-round learning loop (requires `--yes`; without it, the command prints an estimate and exits 2):

```zsh
PYTHONHASHSEED=999 .venv/bin/python -m crossword run-dev --yes --fresh
```

Without `--fresh`, finished rounds in `logs/dev/` are skipped. With `--fresh`, outputs are staged in a temp directory and replace the saved logs only if all 5 rounds succeed.

Run a complete unseen final day using the frozen v1 state:

```zsh
PYTHONHASHSEED=999 .venv/bin/python -m crossword run-final --yes --use-v1 --days 2026-12-31
```

Validate any puzzle JSON:

```zsh
.venv/bin/python -m crossword check submission/final-1.json
```

Run the unit and integration tests (no live calls):

```zsh
.venv/bin/python -m pytest -q
```

## Reproducing results

Offline replay requires a local data bundle (`data/dev_replay_bundle.tar.gz`) containing cached articles, pools, and LLM replies for `2026-12-25` to `2026-12-29`. It is not committed because it contains full article text from Indian Express, The Guardian, The Hindu, and BBC, and is available on request.

With the bundle unpacked into `data/`, both commands replay all 5 rounds with 0 live calls:

```zsh
mkdir -p data
tar -xzf data/dev_replay_bundle.tar.gz -C data
PYTHONHASHSEED=999 .venv/bin/python -m crossword baseline --yes --fresh
PYTHONHASHSEED=999 .venv/bin/python -m crossword run-dev --yes --fresh
```

Without the bundle, runs are live and require `GROQ_API_KEY`. Every live command caches calls on disk and prints cost estimates before running.

To run 5 rounds on recent dates (no code changes needed, because RSS drops `2026-12-25` to `2026-12-29` over time):

1. Copy `config.toml` to `local_config.toml` and replace `dev_days` with 5 recent IST dates (`D1` to `D5`).
2. Fetch those days into `data/articles/`:

```zsh
.venv/bin/python -m crossword fetch --days D1 D2 D3 D4 D5 --max-per-topic 35
```

3. Run with `--config` before the subcommand:

```zsh
PYTHONHASHSEED=999 .venv/bin/python -m crossword --config local_config.toml run-dev --yes --fresh
```

## Project layout

| Path | Contents |
|---|---|
| `crossword/` | News, grid, candidates, creator, player, model, loop, CLI |
| `creator_state/` | Saved Beta states (`round_0` to `round_5` for v1) |
| `logs/` | Baseline, v1 dev, final, and plain-language logs |
| `submission/` | Final puzzle JSON files (`final-1.json` so far) |
| `starter/` | Provided puzzle checker (`check_puzzle.py`) |
| `tests/` | Offline unit, isolation, and player-freeze tests |
| `docs/` | One-page report (`ONE_PAGER.md`) and design docs |

## Limitations and unused experiments

- **Small sample:** Five dev rounds (15 persona-rounds) carry wide variance.
- **Player vs human:** BM25 retrieval and confidence-first ordering make the give-up limit less punishing than in human play.
- **Judge gaps:** A single LLM judge can miss subtle contradictions and causal reversals (for example, `ANIME` in `final-1.json` reversed cause and effect).
- **Model caps:** Groq free tier limits are 100 requests/day and 8,000 tokens/minute per model (200,000 tokens/day on `openai/gpt-oss-120b`).
- **Experiments not used in the finals:** A headline-anchor live run (`run-dev-v3`, halted after round 1 at 3/3/2, 40 calls, 75,768 tokens), an offline anchor model (`build-v3-offline`, built from 232 deduplicated attempts), and an adaptive prompt prototype (`run-dev-v2`) were tested separately and not used for `submission/`.

Full details, clue audits, and results are in [docs/ONE_PAGER.md](docs/ONE_PAGER.md) and [logs/PLAIN_IMPROVEMENT_LOG.md](logs/PLAIN_IMPROVEMENT_LOG.md).
