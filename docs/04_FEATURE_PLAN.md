# 04 - Feature plan (F0-F9). One feature at a time. Stop after each report and wait for "approved Fx".

Each feature ends with: tests pass -> commit with one line saying what was done (no feature number) -> report (docs/06, at most 10 lines) -> STOP. Estimates are rough hours of work.

## F0 (1.5h) - Setup, cached LLM client, budget plan
Build: repo, package skeleton, config.toml (dates, models, band, seeds), .gitignore, .env.example, README skeleton. llm.py: Groq OpenAI-compatible client, key from env, disk cache by (model, messages, params), retry with backoff, token and call counters, strict JSON helper with validation and one repair retry. cli check using the provided checker logic. Token-estimate helper used by run-dev and baseline (--yes flag).
Acceptance: `check starter/sample_puzzle.json` prints PASS; a live ping works and is a cache hit the second time; model list printed; creator and player models chosen and DIFFERENT; observed requests per minute and tokens per day for each model; a budget plan that fits those caps (using docs/02 levers); tests for cache, JSON repair, estimate-and-exit without --yes.

## F1 (3h) - News ingestion (gate)
Build: news.py per design section 4; day-completeness logic and ledger.
Acceptance: for all 8 days, a table of usable articles, per-topic counts and share with verified IST date; provider used per day; completeness check demonstrated on a day that has just ended. Target at least 40 articles and at least 8 per topic per day.
GATE: if past days cannot be fetched reliably, STOP and report options before building anything else. Final days that have not happened yet cannot be fetched; test the pipeline on dev days and today, and say so.

## F2 (2.5h) - Grid engine, tested on real pool sizes
Build: grid.py per design section 6 and a wrapper that validates a layout with the real checker (dummy empty plays).
Acceptance: (a) unit tests on hand lists; (b) 200 seeded runs on 3 pools all pass the checker; (c) EVIDENCE: pools of 30, 45 and 60 words taken from the real F1 articles with a code-only extraction (capitalised tokens and frequent nouns, 3-9 letters, no LLM) over at least 5 days: success rate of finding at least 15 distinct valid layouts in under 10 s, with and without topic quotas of 3/3/2; (d) negative test: an unintended 2-letter run is rejected; (e) banned and preferred sets work.
If (c) is weak, report it with numbers and a fix proposal; do not move on silently.

## F3 (3h) - Candidate pool, clue generation, judge
Build: proposal (answers only), code verification, features; clue generation for given words in a given style; deterministic clue checks; passage-only judge; the ban-and-rebuild loop hook (the creator in F4 calls it).
Acceptance: on one dev day, pool size per topic and a rejection-reason table; clue checks reject a crafted bad clue (answer hidden as a substring); judge returns structured results on 8 words from one call; call and token counts per stage versus docs/02.

## F4 (3h) - Creator v0 and the fixed player (then FREEZE the player)
Build: creator.py round-0 selection (priors, simulator, 8-cell model, layout choice, style assignment, ban-and-rebuild loop) and player.py per design section 8, corpora, BM25, fingerprint, isolation tests, assembly of a full puzzle file with plays.
Acceptance: one dev-day puzzle printed as plain text (grid, clues, sources) for Kavya to read; passes the checker WITH plays; isolation tests pass; a second run is identical from cache; predicted vs actual solves printed. Then write player_fingerprint.txt, commit, tag "player-frozen".

## F5 (2h) - Round runner, improvement log, frozen baseline
Build: loop.py round runner (must wait on rate limits or resume from cache with the same command and no hand edits), logs.py (improvement_log.json and .md written by code), seen-days ledger, `baseline` (learning off) over the 5 dev days with the cost estimate and --yes.
Acceptance: `baseline --yes` runs end to end; 5 puzzles pass the checker; rate-limit wait/resume tested; a log entry per round; a table of solves per persona per round and distance from the band.

## F6 (3h) - Learning and the simulated-player test
Build: Beta updates with censoring, calibration error, state versioning (creator_state/round_N), log of cell deltas and composition.
Acceptance: simulated-player test over 200 seeds reports how often learning vs frozen puts all three personas in [5,6] by round 5; tests for censoring and for state save/load; example state diff printed.

## F7 (1.5h, mostly waiting) - run-dev versus baseline
Build/run: `run-dev --yes` with one command and no human input; compare against the F5 baseline on the same days.
Acceptance: 5 log entries with solves per persona and what changed; side-by-side table; honest reading including noise; all puzzles pass the checker; Kavya reads 3 puzzles and signs off on quality. If creator code must change after this, re-run run-dev AND baseline so the logs match the final code (warn with token cost first).

## F8 (0.5h) - Final run on unseen complete days
Run: `run-final` starting about 00:30 IST on 3 Jan after the Jan 2 completeness check passes. State frozen at round 5, learning off.
Acceptance: ledger proves the 3 days are unseen and complete; submission/final-1..3.json each PASS the checker; each has plays for all 3 personas; table of solves per persona per puzzle.

## F9 (1.5h) - One-pager, README, submission pack
Build: one page (key choices, rejected options, what the creator learned with real numbers, whether it improved with honest noise caveat, where the player differs from a real person: it knows the world from pretraining, has fixed give-up and confidence rules, retrieves rather than remembers, never tires or gets bored, does not read the whole news like a person, and so on), README with exact run steps and runtime, repo cleanup (no keys, no data/), email text with the exact subject "Crossword Assignment - Kavya Raghavendran".
Acceptance: fresh clone plus steps reproduces the checker pass from cached data; R1-R10 ticked with evidence.

## Optional, only if Kavya asks
- O1: LLM analyst and lessons.md (about 20k tokens over 5 rounds).
- O2: empty-corpus control for the one-pager (one puzzle, about 12k tokens).
