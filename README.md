# dubdub Crossword Engine

Self-improving daily news crossword creator and fixed player agent (Python 3.11+).

## Fresh-clone setup

```zsh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export GROQ_API_KEY=your_key_here
```

Keys are read from `GROQ_API_KEY` only (see `.env.example`). Never commit `.env` or `data/`.

## Data layout (gitignored)

`data/` is not committed (raw article text and LLM caches stay local).

### Reproducing the 5 dev rounds offline (using local replay bundle)

If you have the local gitignored replay bundle `data/dev_replay_bundle.tar.gz` (articles, pools, and LLM cache for `2026-12-25..29`):

```zsh
mkdir -p data
tar -xzf data/dev_replay_bundle.tar.gz -C data
.venv/bin/python -m crossword baseline --yes --fresh
.venv/bin/python -m crossword run-dev --yes --fresh
```

### Fetching fresh days online

On a machine without `data/dev_replay_bundle.tar.gz`, fetch days first (note: direct publisher RSS feeds roll off after roughly 5-7 days, so historical dev days cannot be re-fetched later):

```zsh
.venv/bin/python -m crossword fetch --days 2026-12-25 2026-12-26 2026-12-27 2026-12-28 2026-12-29 --max-per-topic 25
```

Note: direct publisher RSS feeds roll off over time, so fetching past dev days works best close to those dates; `2026-12-30` is kept as a held-out comparison day.

To protect final days before RSS rolls off (no LLM calls, prints counts only, never marks the day seen):

```zsh
.venv/bin/python -m crossword snapshot 2026-12-31
.venv/bin/python -m crossword snapshot 2027-01-01
.venv/bin/python -m crossword snapshot 2027-01-02
```

Each `snapshot` refuses days that are already seen or not ended + 30 minutes IST.

## Commands

```zsh
.venv/bin/python -m pytest -q
.venv/bin/python -m crossword check starter/sample_puzzle.json
.venv/bin/python -m crossword models
.venv/bin/python -m crossword baseline --yes
.venv/bin/python -m crossword run-dev --yes
.venv/bin/python -m crossword run-dev-v2 --yes
.venv/bin/python -m crossword run-dev-v2 --yes --fresh
.venv/bin/python -m crossword build-v3-offline
.venv/bin/python -m crossword run-dev-v3 --yes
.venv/bin/python -m crossword run-dev-v3 --yes --fresh
.venv/bin/python -m crossword compare-heldout-v3 --yes
.venv/bin/python -m crossword run-final --state-dir creator_state/v3_offline --days 2026-12-31 2027-01-01 2027-01-02 --yes
```

`baseline`, `run-dev`, `run-dev-v2`, `run-dev-v3`, `compare-heldout`, `compare-heldout-v3`, and `run-final` print estimated calls/tokens and remaining quota and exit with code 2 unless `--yes` is passed.

- `baseline`: learning off, uses `creator_state/round_0`, writes `logs/baseline/` and `logs/baseline_log.{json,md}`.
- `run-dev` (**v1**): the live 5-round learning loop (`creator_state/round_0..5`, `logs/dev/`, `logs/improvement_log.{json,md}`). **Did not beat the baseline** (`7/15` vs `7/15` in `[5,6]`, mean dist `4.50` vs `3.10`).
- `run-dev-v2`: adaptive `help_level` (0/1/2) on, uses `creator_state/v2/`, writes `logs/dev_v2/` and `logs/improvement_log_v2.{json,md}`.
- `build-v3-offline`: **no LLM calls**. Learns `creator_state/v3_offline` (`own/other x anchor low[0-1]/high[2+]`, `Beta(2,2)` priors) from deduplicated logged plays in `logs/baseline`, `logs/dev`, and `logs/dev_v3` — **not** from a new live 5-round loop.
- `run-dev-v3`: 4-cell anchor creator (`creator_state/v3/`, `logs/dev_v3/`, `logs/improvement_log_v3.{json,md}`). High-anchor prompts require 2 distinctive headline words picked by code (never the answer); low-anchor prompts list headline words to avoid; missing the anchor target logs requested vs actual without retrying or swapping.
- `compare-heldout-v3`: compares `creator_state/v3/round_0` vs `creator_state/v3/round_5` on the exact same candidate pool for `2026-12-30` (learning off).
- `run-final`: uses `creator_state/v2/round_5` by default (pass `--state-dir creator_state/v3_offline` for `v3_offline`, `--use-v3` for `creator_state/v3/round_5`, `--use-v1` for `creator_state/round_5`, and optional `--days YYYY-MM-DD ...` keeping `final-1/2/3` numbering), learning off, strict quality checks ON, loads days via `load_day_for_final`, writes `submission/final-1..3.json`.
- Safe `--fresh`: `baseline`, `run-dev`, `run-dev-v2`, and `run-dev-v3` stage `--fresh` outputs in a temp directory and promote them only after all rounds pass, so a failed run never overwrites committed logs. On a rate-limit pause, `--fresh` returns exit code 3 without touching committed files.

## Frozen player

The player (`crossword/player.py`, `THETA = 0.5`, model `qwen/qwen3.8-27b`) is frozen at tag `player-frozen` with fingerprint in `player_fingerprint.txt`. `tests/test_player_freeze.py` fails if it changes.
