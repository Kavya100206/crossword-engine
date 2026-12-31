# 03 - Solution design (lean version; if you disagree, stop and argue with evidence)

## 1. Core idea
Difficulty is controlled by what the creator picks: which news words become answers, their topic, whether the word is guessable from a headline (tier H) or only from the article body (tier B), and how the clue is written (style: direct or indirect). The creator keeps a small DIFFICULTY MODEL that predicts, per persona, the chance of solving a word with given properties. After each round it updates the model from how the fixed player actually played, simulates the personas' runs (including the give-up rule), and chooses the next puzzle whose predicted solves land in the 5-6 band for all three personas. What it changed is saved as versioned state and logged by code.

## 2. Data flow (grid first, judge second)
```
news(day D) -> articles (IST-day filtered, full text, topic)
 -> proposal (LLM: answers only, from headline + lead) -> code-verified POOL (~60 words, no clues yet)
 -> grid engine builds K~15 layouts from the full pool (no tokens)
 -> creator picks the best layout with the difficulty model; assigns a clue style to each word
 -> generate clues ONLY for the 8 layout words + ~4 reserves, in their assigned style
 -> deterministic clue checks (checker substring rule, length)
 -> judge ONLY those words, passage around the answer only
 -> if a word fails: ban it, rebuild from the full pool preferring already-verified words, repeat (max 3 loops)
 -> puzzle (no plays) -> fixed player plays -> plays -> learn -> state_{r+1} -> next day
```

## 3. Package layout
```
crossword/ config.py llm.py news.py candidates.py grid.py creator.py model.py player.py loop.py logs.py cli.py
tests/     test_grid.py test_checks.py test_player_isolation.py test_model_sim.py test_budget.py
config.toml  data/ (gitignored)  creator_state/round_N/  logs/  submission/  player_fingerprint.txt
```
CLI (`python -m crossword ...`): fetch, make-puzzle, play, run-dev (--yes), baseline (--yes), run-final, check. run-dev and baseline print a token estimate and exit unless --yes.

## 4. News layer (news.py)
- Per IST day: real articles with title, url, source, published time, full text, topic in {sports, entertainment, current_affairs, other}.
- Past days are the hard part. Try, in order, and report which works (VERIFY): GDELT DOC 2.0 (date ranges, about 1 request per 5 s); Google News RSS search with after:/before: operators (resolve redirect links or drop); publisher RSS for the latest days.
- Full text via trafilatura. Keep an article only if at least 400 words, its date falls on the target IST day, and it is not obviously paywalled.
- Topic: use the feed section when present; otherwise one batched LLM classification of headlines, cached.
- Dedup near-identical titles. Target at least 40 usable articles per day, at least 8 per main topic.
- Day completeness: see AGENTS.md (IST day end + 30 minutes + sanity check). Never commit article text.

## 5. Candidate pool (candidates.py) - answers first, clues later
- Proposal (LLM, cheap model if possible): per batch of about 10 articles, input title + first ~120-150 words; output strict JSON list of {answer, article_id}. Answers are ONE token A-Z, 3-9 letters, nouns or names or strong verbs that the article uses.
- Code verification (no LLM), count rejection reasons: regex ^[A-Z]{3,9}$ after uppercase and accent stripping; answer appears as a whole word in the full article text; published IST date equals news_date; source url starts with http; no duplicate answers; not a pure stopword or generic filler (small blocklist).
- Features per candidate: topic, tier (H if the answer appears in the source headline or any headline that day, else B), answer_len, article_len, answer frequency in the day pool.
- Target pool about 60 words with at least 10 per main topic. Report the real size.

## 6. Grid engine (grid.py) - pure code
- Seeded randomized backtracking "grow" search over the pool. Place word 1; repeatedly add a word crossing one or more existing letters in the perpendicular direction (no consecutive occupied cells along the placed word). Placement is legal only if it fits the 9x9; covered cells are empty or hold the same letter; the cells before and after the word are empty or off-grid; and every NEW cell has empty perpendicular neighbours except at crossings. After 8 words verify with the checker logic. Many restarts, time limit per call (default 3 s).
- Output K about 15 distinct valid layouts (8 words, positions) per call. Must match check_puzzle.py numbering exactly. Accepts a "banned" set and a "preferred" set (verified words get a bonus).
- F2 must show evidence that this succeeds on pools of the REAL size and shape (about 30, 45 and 60 words with real-word length distributions), with and without topic quotas. If it fails, say so and propose fixes (more restarts, more short words, loosen quotas). Never loosen the checker rules.

## 7. Creator selection (creator.py, model.py)
- State: creator_state/round_N/difficulty_model.json (and policy.json for small defaults such as band [5,6], target 5.5, reserve count).
- Difficulty model: Beta(alpha, beta) per cell, cell = (expertise own|other) x (tier H|B) x (style direct|indirect) = 8 cells. Priors are design guesses: say so. Indirect prior mean = direct prior mean minus about 0.2, with weak strength (about 4 pseudo-observations). Use the posterior MEAN (no Thompson sampling).
- Scoring a layout: for each persona, Monte Carlo (500 runs) of that persona's play using the cell probabilities: attempt words in descending probability, each succeeds with that probability, miss streak reaching the persona limit (3, 4, 6) ends the run. Layout score = sum over personas of P(solves in [5,6]) + small bonuses (topic variety, source variety, interlock) - penalties (recently used answers).
- Style assignment: for each candidate layout the creator picks, per word, the style (direct or indirect) that maximizes the score (greedy is fine).
- Clue styles. direct = close to the headline or lead wording (easy to match by retrieval). indirect = describes the thing obliquely using one concrete fact from the passage. Clues are generated only for the 8 layout words and about 4 reserves, one style each, in one or two batched calls. Code checks every clue with the checker's substring rule, length 20-110 characters, no stale-sensitive words (current, latest, new, now, today) unless dated.
- Judge: one batched call; input per word = passage around the answer (about 300 tokens), the clue, the answer; output {supported, unique, reason}. Reject unsupported or ambiguous. On any failure: ban that word, rebuild from the FULL pool with a bonus for already-verified words, clue and judge only the new words, max 3 loops. Never ship a word the judge rejected: after 3 loops, use a layout made only of passed words; if none exists, allow 3 more loops, then stop with a clear error.

## 8. Player (player.py) - FIXED from the end of F4
- play(puzzle_public, persona, corpus) -> plays entry + detail log. puzzle_public has ONLY grid shape, ids, directions, positions, lengths, clues. Never answers, sources, topics, tiers or styles.
- Corpus per persona built by code: FULL text for articles of the persona's topic; titles only for all other articles including "other". Built from the whole day's pool (not just the 8 source articles). Retrieval = BM25, short passages trimmed per word so every request + output fits comfortably under 8,000 tokens (TPM cap).
- Batched guess step (player model, temperature 0, JSON, `THETA = 0.5`, sized for 100 RPD):
  1. Initial call: ONE call per persona scoring all 8 open words at once (clue, length, known-letter pattern, top trimmed passages per word). Output JSON list of `{word, guess, confidence}`. Wrong length or non A-Z becomes `""`.
  2. In code (fixed rules, blind to answers until grading a submitted guess): repeatedly pick the highest-confidence unsolved word; if `confidence >= 0.5` submit the guess, else submit `""` (a miss). Correct resets the miss streak; wrong or empty increments it. Stop when all 8 are attempted or streak >= limit (`gave_up = true`).
  3. Re-query: when a correct guess fills crossing letters on unsolved words, make ONE batched re-query containing ONLY the remaining unsolved words whose crossing pattern changed (keeping previous confidences for unchanged words). Cap total calls per persona (default 6).
- `puzzle_public` MUST never include `answer`, `source`, `topic`, `tier`, or `style`; tests assert none of those fields appear in player inputs.
- Prompt + `max_tokens` must fit comfortably under 8,000 tokens per call (trim passages per word to stay well below TPM).
- `THETA = 0.5` is fixed before any player run and never tuned from results.
- player_fingerprint = hash(player source, prompt templates, model name, THETA, retrieval settings, batching/call cap). Written to every play log, the improvement log and player_fingerprint.txt. Test fails on change after the freeze.
- Isolation tests: no answers or styles in the prompt except via article text; sports corpus has no body text of non-sports articles; no state between puzzles; prompt+max_tokens budget stays safely under 8,000 tokens.

## 9. Learning (loop.py, model.py)
After each round, from plays only:
1. Observation table: persona x word -> solved, attempted, order index, confidence, plus the word's features and style. Words never attempted because the persona gave up are censored: log, do not count as failures.
2. Update Beta cells with attempted words.
3. Compare predicted vs actual solves per persona (calibration error); log it.
4. Save creator_state/round_{r+1}/. Next round's selection uses the updated model, so the chosen composition changes (topic counts, B-tier share, indirect share).
5. Improvement log entry (written by code): round, news_date, puzzle_id, solves per persona, gave_up flags, distance to target, predicted vs actual, cell deltas, composition of the puzzle (topics, tiers, styles), judge failures and rebuild loops, player_fingerprint, calls and tokens.
Optional O1 (only if Kavya asks): an LLM analyst that proposes up to 3 clue-style rules per round, schema-validated, written to lessons.md and included in the clue prompt.

## 10. Proving the improvement (honestly)
- Per round: |solves - 5.5| per persona and how many personas are inside [5,6].
- Frozen baseline: same 5 dev days, learning off (round-0 state), same cached player. Compare tables.
- Simulated-player test (no LLM): a fake player with hidden true cell probabilities; across about 200 seeds, how often the learning creator puts all three personas in the band by round 5 versus frozen. Tests the logic without noise.
- With 5 rounds and 8 words, noise is large. Say so. Final results on 3 unseen days are the real test.

## 11. Final run
Freeze creator_state/round_5. Refuse incomplete or seen days. Learning off. Write submission/final-1..3.json, run the checker, copy the improvement log. Reproducible from cache.

## 12. Making puzzles fun (cheap version)
Topic mix, short concrete clues, real words, no stale wording, judge for uniqueness. Kavya reads the puzzle printed as plain text in F4 and three puzzles in F7. No HTML renderer.

## 13. Cut or optional
Cut: grounding judge on the whole pool, 12-cell model, three clue levels, Thompson sampling, HTML renderer, per-candidate uniqueness flag, K of 30 layouts. Optional: O1 analyst + lessons.md, O2 empty-corpus control (one puzzle, 24 calls, about 12k tokens). Rejected: fine-tuning, free-form prompt self-rewrite, pre-testing candidates with the real player inside a round, embedding APIs.
