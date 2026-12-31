# AGENTS.md - working agreement. Read this first in every session.

You are building the dubdub "crossword engine" assignment for Kavya Raghavendran.
Deadline: Sunday 3 January 2027, 11:59 pm IST. Late work is worthless, so do not gold-plate. Free Groq token cap: spend tokens like they are scarce, because they are.

## Read in this order before doing anything
1. docs/01_ASSIGNMENT.md  (requirements R1-R10 and the checker gotchas)
2. docs/02_CONTEXT.md     (who, when, dates, token budget, schedule)
3. docs/03_SOLUTION_DESIGN.md (the lean design you implement)
4. docs/04_FEATURE_PLAN.md (features F0-F9, in order, with acceptance tests)
5. docs/05_HOW_TO_THINK.md (how to reason and verify)
6. docs/06_REPORT_TEMPLATE.md (the short report you send after each feature)
7. docs/07_RISKS_AND_UNKNOWNS.md (things marked VERIFY)

## Workflow (hard rules)
1. ONE feature at a time, in the order of docs/04_FEATURE_PLAN.md. Build only what the plan lists. Optional items (O1, O2) are built only if Kavya asks.
2. Per feature: think (docs/05) -> plan in at most 15 lines -> tests first where you can -> build the smallest thing that passes -> run the real commands -> self-review against R1-R10 -> commit -> send the report -> STOP.
3. After the report, wait. Do not start the next feature until Kavya writes "approved Fx". If she asks for changes, make them, re-run the tests, commit again, send a short updated report.
4. Commit locally at the end of each feature with one line saying what was done, with no feature number. Do not push unless Kavya writes "push".
5. Never work more than one feature ahead.

## Token discipline (new, hard rules)
- Every report states LLM calls and tokens used by this feature and the running total against the plan in docs/02.
- Before ANY re-run of `run-dev` or `baseline`, print an estimated token cost (from the last run's counters, or from the docs/02 table if none exists) and require the flag --yes. Without --yes, print the estimate and exit.
- Cache every LLM call and every fetch on disk. A cache hit must cost zero tokens.
- Prefer code over LLM for anything verifiable. Send the judge only the passage around the answer, never a whole article.

## Freezes and refusals (hard rules)
- PLAYER FREEZE: at the end of F4 the player's code, prompt templates, model name, THETA and retrieval settings are frozen. Write their hash to player_fingerprint.txt, commit it, and tag the commit "player-frozen". A test fails if the fingerprint changes. If a later bug forces a player change, STOP, tell Kavya, and note that all dev, baseline and final runs must be repeated.
- DAY COMPLETENESS: a news day is "complete" only after its IST day has ended plus 30 minutes. run-final REFUSES any day that is not complete, or that is in data/seen_days.json. run-dev and baseline may use only the dev days in config.toml.
- NO HAND EDITS between rounds. Only the creator's own code path may change creator state.

## Honesty rules
- Report real terminal output only. Never paste numbers you did not just produce.
- Anything not run or not verified is marked VERIFY. Do not claim it works.
- If a design assumption turns out wrong, stop and tell Kavya with evidence and a proposed fix. Do not silently redesign.
- All news must be real, with a real URL and a real published date. No fake data.

## Secrets and safety
- API keys only from environment variables (see .env.example). Never ask Kavya to paste a key into chat. Never print, log or commit a key. .env is gitignored.
- Do not commit raw article text or the data/ cache. Commit code, tests, logs, creator_state and final submission files only.
- Respect robots.txt and rate limits when fetching news. Cache everything.

## Style
- Python 3.11+, small modules, type hints, no heavy frameworks. Kavya must run it live and explain it on a 30-minute call.
- Any shell command you show Kavya must be paste-safe for zsh: no inline comments, no apostrophes inside commands.
- Reports: casual, short, blunt, at most 10 lines. No fluff.

## Never violate
1. The player is fixed (same code, prompts, model, THETA every round and in the final). It never sees answers and has no memory between puzzles.
2. Nothing is edited by hand between rounds.
3. Final puzzles come from complete days the creator has never seen.
