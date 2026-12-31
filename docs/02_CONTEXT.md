# 02 - Context, dates, budget, schedule

- Who: Kavya Raghavendran, student (BITS Pilani CS, IIT Madras Data Science), Bengaluru. Has built eval harnesses, support agents with hard gates, and LLM-judge validation (GroundCheck, ProcureLens, ReplyForge). This is a hiring assignment; a 30-minute call follows where she runs the agent and explains it. Code must be small and defensible.
- Now: Thursday 31 December 2026. Deadline: Sunday 3 January 2027, 11:59 pm IST.
- Dates (IST; news_date = the IST calendar day an article was published):
  - Dev rounds: 2026-12-25, 12-26, 12-27, 12-28, 12-29
  - Final days: 2026-12-31, 2027-01-01, 2027-01-02 (must stay unseen and complete)
  - 2026-12-30 spare (the sample file uses it; avoid)
  - All in config.toml. Ledger: data/seen_days.json. A day is complete only after its IST day ends plus 30 minutes AND passes a sanity check (at least 40 usable articles and at least 5 published after 18:00 IST; VERIFY the thresholds on dev days).
- Environment: Kavya's Mac, zsh, Python 3.11+ (VERIFY), internet. LLM provider: Groq via its OpenAI-compatible API; key in env GROQ_API_KEY set by Kavya. Model names are VERIFY: in F0 list available models and pick a creator model and a DIFFERENT player model; record in config.toml.
- Libraries: standard library plus requests, trafilatura, feedparser, pytest.

## Schedule (leaves a buffer; final run just after midnight 2-3 Jan)
| Day | Plan | Rough hours |
|---|---|---|
| 31 Dec | F0, F1 (news gate tonight), start F2 | 1.5 + 3 + 1 |
| 1 Jan | finish F2, F3, F4, F5 | 1.5 + 3 + 3 + 2 |
| 2 Jan | F6 (learning + simulated test), F7 (run-dev vs baseline) in the morning. Code freeze by 6 pm. Draft the one-pager from dev results | 3 + 1.5 |
| 2-3 Jan | F8 final run starting 00:30 IST on 3 Jan, after the Jan 2 completeness check passes | 0.5 |
| 3 Jan | F9 one-pager, README, email. Submit by about 2 pm | 1.5 |
Total about 21.5 hours of core work. If the Jan 2 news is too thin at 00:30, the final cannot run; test completeness behaviour in F1 on a day that has just ended.

## Token budget (assumptions written out; measure and replace with real counters in F0 to F5)
Assumptions: about 60 usable articles per day; proposal input = title + first 150 words ~ 220 tokens per article; clue generation ~350 tokens per word; judge passage ~450 tokens per word; player call ~800 tokens (clue, pattern, 5 short passages); about 10 guess calls per persona per puzzle.
| Item | Calls | Tokens |
|---|---|---|
| Proposal (answers only), 60 articles in 6 batches | 6 | ~16k |
| Topic classification (only if feed has no section) | 1 | ~3k |
| Clue generation, 8 layout words + 4 reserves, 1 style each | 2 | ~6k |
| Judge, 8 words, passage only (one batched call) | 1 | ~4.5k |
| Rebuild allowance (about 1.5 loops, new words only) | 2 | ~5k |
| Creator per puzzle | ~12 | ~35k |
| Player per puzzle (3 personas) | ~30 | ~27k |
| One full puzzle-run | ~42 | ~62k |
Runs: run-dev 5 x 62k = 310k; baseline 5 x ~46k (proposal cached) = 230k; final 3 x 62k = 186k; development test runs on 2 puzzles through F3-F5 = 124k. Core total about 850k tokens, about 445k creator-side and about 405k player-side. Optional: analyst O1 about 20k, empty-corpus control O2 about 12k.
Spread over three days that is roughly 150k per day creator and 135k per day player. That may exceed a free daily cap (VERIFY in F0). Levers, in order: cap article text for proposals at 120 words; use the smaller model for proposals and classification; top-3 passages for the player; cap guess calls at 12 per persona; run baseline on 3 days instead of 5 (say so in the one-pager); spread runs across days; use two models for the creator tasks so caps are separate. F0 must output a budget plan that fits the observed caps.
