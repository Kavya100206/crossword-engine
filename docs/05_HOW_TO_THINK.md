# 05 - How to think (use this before every feature)

1. Start from the constraints, not the code. Re-read the R-items and the checker gotchas that touch this feature. Write them as a checklist of what could silently fail.
2. Restate the feature in 3 sentences: input, output, what proves it works. If you cannot, ask Kavya one question and wait.
3. Decide what must be deterministic code and what may use an LLM. Anything checkable by code (grid validity, dates, "answer appears in article", "clue contains answer", ledger of days, JSON schema) is code. LLMs only do language work: proposing candidates, writing clues, judging grounding, guessing as the player, analysing a round.
4. Tests first where possible. Include one negative test per rule (a bad input must be rejected).
5. Smallest build that passes. No frameworks, no premature abstraction, no features not in the plan.
6. Every LLM call: temperature 0 unless there is a reason, strict JSON with validation, one repair retry, cached on disk, token-counted. Tokens are scarce: send passages, not articles.
7. Verify with real output. Run it. Paste the actual output. If a number is not from a run you just did, do not write it.
8. Self-review before the report: walk the R-checklist and the "three things that must never be violated" in AGENTS.md. Look for leaks (answers reaching the player), hidden hand-tuning, and anything that would embarrass Kavya on the live call.
9. Say what is weak. Limitations go in the report. Marking something VERIFY is a feature, not a failure.
10. Stop at the end of the feature. Wait for "approved Fx".

Thinking habits specific to this project:
- The learning signal is tiny (about 24 word-persona outcomes per round). Prefer simple estimators with sensible priors over anything that needs lots of data.
- Count what changed because of learning versus because the day's news was easy or hard. Compare against the frozen baseline on the same days.
- Treat the player as an experimental instrument: fixed, logged, fingerprinted.
- Always ask "could a reviewer say this was tuned by hand?" If yes, restructure so the code decides.
