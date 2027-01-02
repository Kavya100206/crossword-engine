# dubdub Crossword Engine

Self-improving daily news crossword creator and fixed player agent (Python 3.11+).

- **Final creator used:** `v1` (`creator_state/round_5`, learning off during finals).
- **Honest headline:** On the 5 dev days (`2026-12-25..29`), **`v1` did not beat the frozen baseline** (`7/15` vs `7/15` persona-rounds in `[5,6]`, mean sum `|solves - 5.5|` = **`4.50` vs `3.10`**).
- **Reports:** [docs/ONE_PAGER.md](docs/ONE_PAGER.md) and [logs/PLAIN_IMPROVEMENT_LOG.md](logs/PLAIN_IMPROVEMENT_LOG.md).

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

If you have the local gitignored replay bundle `data/dev_replay_bundle.tar.gz` (articles, pools, and LLM response cache for `2026-12-25..29`):

```zsh
mkdir -p data
tar -xzf data/dev_replay_bundle.tar.gz -C data
PYTHONHASHSEED=999 .venv/bin/python -m crossword baseline --yes --fresh
PYTHONHASHSEED=999 .venv/bin/python -m crossword run-dev --yes --fresh
```

Note: `data/dev_replay_bundle.tar.gz` contains full article text from Indian Express, The Guardian, The Hindu, and BBC, so it is intentionally **not** committed to git.

### Fetching fresh days online

Direct publisher RSS feeds roll off after roughly 5–7 days, so historical dev days cannot be re-fetched later:

```zsh
.venv/bin/python -m crossword fetch --days 2026-12-25 2026-12-26 2026-12-27 2026-12-28 2026-12-29 --max-per-topic 25
```

To snapshot complete unseen final days (no LLM calls, prints counts only, never marks the day seen):

```zsh
.venv/bin/python -m crossword snapshot 2026-12-31
.venv/bin/python -m crossword snapshot 2027-01-01
.venv/bin/python -m crossword snapshot 2027-01-02
```

Each `snapshot` refuses days that are already seen or not ended + 30 minutes IST.

## Commands

```zsh
.venv/bin/python -m pytest -q
.venv/bin/python -m crossword check submission/final-1.json
.venv/bin/python -m crossword models
PYTHONHASHSEED=999 .venv/bin/python -m crossword baseline --yes
PYTHONHASHSEED=999 .venv/bin/python -m crossword run-dev --yes
PYTHONHASHSEED=999 .venv/bin/python -m crossword run-final --yes --use-v1 --days 2026-12-31
```

All live commands print estimated calls/tokens and remaining quota and exit with code 2 unless `--yes` is passed.

### Paths used in the finals
- `baseline`: learning off, `creator_state/round_0`, writes `logs/baseline/` and `logs/baseline_log.{json,md}`.
- `run-dev` (**v1**): the live 5-round learning loop (`creator_state/round_0..5`, `logs/dev/`, `logs/improvement_log.{json,md}`). **Did not beat the baseline** (`7/15` vs `7/15`, mean dist `4.50` vs `3.10`).
- `run-final --use-v1`: runs unseen complete days with frozen `creator_state/round_5` and strict quality checks ON, writing `submission/final-1..3.json` and `logs/final_log.{json,md}`.

### Completed final puzzles
- `submission/final-1.json` (`2026-12-31`, `v1`): `PASS` checker, solves `8/4/6` (`1/3` in `[5,6]`, sum dist `4.5`, `29` calls / `46,664` tokens). Manual audit flagged `ANIME` (reversed cause/effect + unattributed `"my"`) and `SHARK` (awkward *"bite of the bull"* phrasing) — left unedited.
- `final-2` (`2027-01-01`) and `final-3` (`2027-01-02`): pending.

### Experiments NOT used in the finals
- `run-dev-v2`: adaptive `help_level` (0/1/2) prototype (`creator_state/v2/`). Not used in the finals.
- `run-dev-v3`: live 4-cell headline-anchor model (`creator_state/v3/`, `logs/dev_v3/`, `logs/improvement_log_v3.{json,md}`). Round 1 finished `3/3/2` (`40` calls / `75,768` tok); Round 2 halted on `gpt-oss-120b` `200k` TPD limit. Not used in the finals.
- `build-v3-offline`: zero-LLM command that builds `creator_state/v3_offline` from deduplicated logged plays (`logs/baseline`, `logs/dev`, `logs/dev_v3`). Tested on one `2026-12-30` scratch puzzle (`5/4/3`, clue faults on `MISRI`/`GUKESH`/`GRAVES`/`ENGLAND`). Not used in the finals.

## Frozen player

The player (`crossword/player.py`, `THETA = 0.5`, model `qwen/qwen3.8-27b`) is frozen at tag `player-frozen` with fingerprint in `player_fingerprint.txt`. `tests/test_player_freeze.py` fails if it changes.

## Safe `--fresh`

`baseline`, `run-dev`, `run-dev-v2`, and `run-dev-v3` stage `--fresh` outputs in a temp directory and promote them only after all rounds pass, so a failed run never overwrites committed logs.
