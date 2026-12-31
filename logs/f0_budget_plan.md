# F0 Observed Groq Limits & Budget Plan (2026-12-31)

## Observed live headers (from `chat/completions` responses)

| Role | Model | RPD (`x-ratelimit-limit-requests`)* | TPM (`x-ratelimit-limit-tokens`)* | RPM | TPD |
|---|---|---:|---:|---|---|
| creator | `openai/gpt-oss-120b` | 100 | 8,000 | VERIFY | VERIFY |
| creator_cheap | `openai/gpt-oss-20b` | 100 | 8,000 | VERIFY | VERIFY |
| player | `qwen/qwen3.8-27b` | 100 | 8,000 | VERIFY | VERIFY |

\* Confirmed rolling window from live reset headers:
- `openai/gpt-oss-120b`: 1 call -> `reset-requests=14m24s` (864s = 86400/100); 2 calls -> `reset-requests=28m48s` (1728s). So `limit-requests=100` is **100 RPD** per model.
- `openai/gpt-oss-120b`: 95 tokens -> `reset-tokens=712ms` (95/8000*60 = 0.7125s). So `limit-tokens=8000` is **8,000 TPM** per model.
- `RPM` and `TPD` are not returned in headers (`VERIFY` on Groq console).

## Reasoning-model note

- `openai/gpt-oss-120b` and `openai/gpt-oss-20b` returned empty `content` with `max_tokens=16` because reasoning consumed the budget.
- With `max_tokens=128` and `reasoning_effort="low"`, `openai/gpt-oss-120b` replied `'PONG'` (79 prompt + 22 completion = 101 tokens).
- `qwen/qwen3.8-27b` replied `'PONG'` directly (20 prompt + 3 completion = 23 tokens).

## Budget fit vs `docs/02_CONTEXT.md` (~850k tokens)

| Model | Planned usage | Fits 100 RPD / 8,000 TPM? |
|---|---|---|
| `openai/gpt-oss-20b` (proposal + topic) | ~7 calls/day x 8 days = ~56 calls total (cached across dev/baseline) | Yes (pace batches to stay under 8k TPM) |
| `openai/gpt-oss-120b` (clues + judge + rebuilds) | ~5 calls/puzzle x 13 puzzles = ~65 calls total | Yes (pace batches to stay under 8k TPM) |
| `qwen/qwen3.8-27b` (player, 3 personas) | ~30 calls/puzzle x 13+2 puzzles = ~450 calls (~360-450k tokens) | **Bottleneck: max ~3 puzzles/day at 100 RPD** |

## Levers to fit caps (using `docs/02_CONTEXT.md`)

1. Cache every LLM call on disk (`data/llm_cache/`); never pay twice for identical prompts.
2. Pace requests per model to stay under 8,000 TPM (and rely on `Retry-After` backoff in `llm.py`).
3. Spread player runs across calendar days (3 puzzles/day max per 100 RPD rolling window) OR discuss with Kavya before F4 whether to use top-3 passages, lower call cap, or run `baseline` on 3 days instead of 5.
4. Use `openai/gpt-oss-20b` for proposals/topic classification (120-word article cap) so `gpt-oss-120b` keeps separate quota for clues and judge.

## F0 actual usage

- 4 live calls, 314 total tokens (1 cache hit = 0 tokens).
- Running total: 314 / ~850,000 planned tokens.
