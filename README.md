# dubdub Crossword Engine

Self-improving daily news crossword creator and fixed player agent (Python 3.11+).

## Setup

```zsh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export GROQ_API_KEY=your_key_here
```

Keys are read from `GROQ_API_KEY` only (see `.env.example`). Never commit `.env` or `data/`.

## Commands (F0)

```zsh
.venv/bin/python -m pytest -q
.venv/bin/python -m crossword check starter/sample_puzzle.json
.venv/bin/python -m crossword models
.venv/bin/python -m crossword ping --role creator
.venv/bin/python -m crossword ping --role player
.venv/bin/python -m crossword run-dev
.venv/bin/python -m crossword baseline
```

`run-dev` and `baseline` print a token estimate and exit unless `--yes` is passed.

## Status

- F0: setup, cached Groq client, checker wrapper, token-estimate guard, budget plan.
- Later features (F1-F9): see `docs/04_FEATURE_PLAN.md`.
