# Budget Plan by Model and Clock Time (F3-F8)

Updated: 2026-12-31 ~15:26 IST after live probes (7 live calls, 528 tokens total so far).

## Raw observed `x-ratelimit-*` headers (2026-12-31)

| Model (role) | `limit-requests` | `remaining-requests` | `reset-requests` | `limit-tokens` | `remaining-tokens` | `reset-tokens` |
|---|---:|---:|---|---:|---:|---|
| `openai/gpt-oss-120b` (creator) | 100 | 97 | `43m12s` | 8000 | 7900 | `750ms` |
| `openai/gpt-oss-20b` (creator_cheap) | 100 | 98 | `28m48s` | 8000 | 7795 | `1.537s` |
| `qwen/qwen3.8-27b` (player) | 100 | 98 | `28m48s` | 8000 | 7853 | `1.102s` |

Notes:
- Groq docs list `30 RPM, 1000 RPD, 8000 TPM, 200000 TPD`, **VERIFY** against Groq console (this account returned `limit-requests: 100`, where `43m12s = 3 x 864s = 3 x 86400/100` matches a 100 RPD rolling window; `RPM` and `TPD` are not exposed in headers).
- Reasoning-model quirk: `openai/gpt-oss-120b` and `openai/gpt-oss-20b` need `reasoning_effort="low"` and `max_tokens >= 128` (`reasoning_tokens` were 9 and 8 on a 1-word reply). `qwen/qwen3.8-27b` does not emit reasoning tokens.

## Model assignments & per-puzzle estimates (from `docs/02_CONTEXT.md`)

- `openai/gpt-oss-20b` (`creator_cheap`): proposal (6 calls, ~16k tok/day) + topic classification (1 call, ~3k tok/day) = **7 calls, ~19k tok/day** (shared/cached across `run-dev` & `baseline`!).
- `openai/gpt-oss-120b` (`creator`): clue gen (2 calls, ~6k) + judge (1 call, ~4.5k) + rebuild allowance (2 calls, ~5k) = **5 calls, ~15.5k tok/puzzle**.
- `qwen/qwen3.8-27b` (`player`):
  - **Current unbatched design** (if console confirms 1000 RPD): ~30 calls, ~27k tok/puzzle (3 personas x ~10 calls each).
  - **Proposed batched design** (if console confirms 100 RPD; settle before F4 freeze):
    - Per persona: 1 call to score & guess all 8 open words (~3k prompt + ~400 out = ~3.4k tok) + 1 batched re-query after crossing letters unlock (~2.2k prompt + ~300 out = ~2.5k tok, average ~1.5 re-queries/persona) -> **2-3 calls/persona = ~7.5 calls, ~18k-22k tok/puzzle** (still blind, memoryless, same persona corpora, same confidence threshold `THETA`).
    - Saves ~4x player RPD (~22 calls/puzzle fewer) AND ~20-30% tokens.

## Clock-time schedule by model with TPD (updated 2026-12-31 22:32 IST)

Note: Groq docs list `200,000 TPD` (`VERIFY` in console) and live headers confirm `100 RPD` / `8,000 TPM` per model.
All 5 dev-day pools are now **cached** (`data/pools/2026-12-25..29.json`), so `openai/gpt-oss-20b` needs **0 calls / 0 tokens** for both official baseline and `run-dev`.

| Window (IST) | Run | `gpt-oss-20b` (RPD / TPD) | `gpt-oss-120b` (RPD / TPD) | `qwen3.8-27b` batched (RPD / TPD) |
|---|---|---:|---:|---:|
| 31 Dec 22:35+ | Official `baseline --yes` (start w/ expiring quota) | 0 / 0 | ~35 / ~90k | ~75 / ~55k |
| 1 Jan (after 17:20 IST reset) | Resume `baseline` if paused + fresh replay (0 live) | 0 / 0 | remainder / <=90k | remainder / <=55k |
| 1 Jan eve -> 2 Jan AM | `run-dev --yes` (R1 cached = 0 live; R2-R5 fresh) | 0 / 0 | ~28 / ~72k | ~60 / ~44k |
| 2 Jan PM (freeze) | Leave >=45 RPD and >=60k TPD untouched after 00:30 2 Jan | 0 / 0 | 0 / 0 | <=55 calls / <=40k tok on 2 Jan |
| **3 Jan 00:30 IST** | **F8 `run-final` (3 unseen days: Dec 31, Jan 1, Jan 2)** | **~18 / ~54k** (<<100 / 200k) | **~21 / ~55k** (<<100 / 200k) | **~45 / ~33k** (<<100 / 200k) |

Measured baseline averages from superseded run (`logs/last_run_counters.json`): ~25 calls / ~39,961 tokens per day across all 3 models combined (`qwen` ~11k tok/day, `120b` ~18k tok/day, `20b` ~18k tok/day when uncached).


Assuming worst-case **100 RPD / 8,000 TPM / 200,000 TPD (TPD VERIFY)** per model — and checking **5-day baseline** fits without cutting to 3 days!

| Window (IST) | Feature / Run | `gpt-oss-20b` (calls / tok) | `gpt-oss-120b` (calls / tok) | `qwen3.8-27b` unbatched (calls / tok) | `qwen3.8-27b` batched (calls / tok) |
|---|---|---:|---:|---:|---:|
| 31 Dec evening | F0+F1 done (no LLM for F1 except optional topic test ~1 call) | 2+1 / ~3k | 3 / ~0.3k | 2 / ~0.04k | 2 / ~0.04k |
| 1 Jan morning | F3 (1 dev day: pool + clues + judge) | 7 / ~19k | 5 / ~16k | 0 / 0 | 0 / 0 |
| 1 Jan afternoon | F4 (1 dev puzzle + player + cache test) | 0 (cached) / 0 | 5 / ~16k | 30 / ~27k | 8 / ~20k |
| 1 Jan evening | F5 `baseline --yes` (5 dev days; day 1 cached) | 28 / ~76k | 20 / ~62k | **120 / ~108k** (exceeds 100 RPD -> split 3 days on 1 Jan + 2 days on 2 Jan AM!) | 32 / ~80k (fits in 1 day!) |
| 2 Jan morning | F7 `run-dev --yes` (5 dev days; proposals cached; new layouts/clues) | 0 (cached) / 0 | 25 / ~78k | **150 / ~135k** (exceeds 100 RPD AND collides with 3 Jan 00:30 final!) | 40 / ~100k (fits in 1 day! Total 2 Jan TPD ~100k < 200k!) |
| 2 Jan afternoon-evening | Cool-down / code freeze by 6 pm; rolling 24h recovery | 0 / 0 | 0 / 0 | Wait needed if unbatched | 60+ RPD & ~100k TPD left at 00:30 |
| **3 Jan 00:30 IST** | **F8 `run-final` (3 unseen days: Dec 31, Jan 1, Jan 2)** | **21 / ~57k** | **15 / ~47k** | **90 / ~81k** (only fits if 0 fresh player calls ran after 00:30 on 2 Jan!) | **24 / ~60k** (fits easily with ~36+ RPD margin!) |

### Key takeaway for 00:30 IST on 3 Jan
- **Under 100 RPD**:
  - `gpt-oss-20b`: 21 calls on 3 Jan << 100 RPD; max day is 1 Jan (~35 calls, ~95k tok << 200k TPD). **Fits with 5-day baseline.**
  - `gpt-oss-120b`: 15 calls on 3 Jan << 100 RPD; max day is 2 Jan (~25 calls, ~78k tok << 200k TPD). **Fits with 5-day baseline.**
  - `qwen3.8-27b`: **unbatched does NOT fit 5-day `baseline` + 5-day `run-dev` + 3-day `final` inside 100 RPD before 3 Jan 00:30 without risking quota exhaustion on 3 Jan.** **Batched player fits ALL 5 baseline days + 5 run-dev days + 3 final days** comfortably (`32` on 1 Jan, `40` on 2 Jan, `24` on 3 Jan; max ~100k TPD vs 200k TPD doc limit).
- **Under 1000 RPD** (if console shows higher limit than header): keep the current unbatched player design; watch **8,000 TPM** (sleep between calls + `Retry-After` backoff) and **200,000 TPD** (never run >~7 full unbatched puzzles/day on `qwen3.8-27b`, and keep 2 Jan `run-dev` <= ~135k tok so 3 Jan 00:30 has >65k TPD or a fresh midnight UTC/rolling window).
- **Baseline decision**: Do **NOT** cut baseline to 3 days — 5-day baseline fits under both 100 RPD (with batched player) and 1000 RPD (unbatched).
- **F0-to-date actual usage**: 7 live calls, 528 tokens (`gpt-oss-120b`: 293, `gpt-oss-20b`: 191, `qwen3.8-27b`: 44).
