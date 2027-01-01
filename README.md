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

`data/` is not committed (raw article text and LLM caches stay local). On a fresh clone, fetch the 5 dev days first:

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
.venv/bin/python -m crossword run-final --yes
```

`baseline`, `run-dev`, `run-dev-v2`, `compare-heldout`, and `run-final` print estimated calls/tokens and remaining quota and exit with code 2 unless `--yes` is passed.

- `baseline`: learning off, uses `creator_state/round_0`, writes `logs/baseline/` and `logs/baseline_log.{json,md}`.
- `run-dev` (v1): learning on, uses `creator_state/round_0..5`, writes `logs/dev/` and `logs/improvement_log.{json,md}`.
- `run-dev-v2`: adaptive `help_level` (0/1/2) on, uses `creator_state/v2/`, writes `logs/dev_v2/` and `logs/improvement_log_v2.{json,md}`.
- `run-final`: uses `creator_state/v2/round_5` (learning off), loads days via `load_day_for_final`, writes `submission/final-1..3.json`.

## Frozen player

The player (`crossword/player.py`, `THETA = 0.5`, model `qwen/qwen3.8-27b`) is frozen at tag `player-frozen` with fingerprint in `player_fingerprint.txt`. `tests/test_player_freeze.py` fails if it changes.
