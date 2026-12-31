# 07 - Risks and unknowns (all of these are VERIFY until tested)

1. Past-day news access. RSS shows only recent items. GDELT / Google News date operators may be rate-limited or return redirect URLs. This is why F1 is early and gated.
2. Publication date correctness. An article's date must fall on the target IST day, and source.published_date must equal news_date for all 8 words. Timezones (UTC vs IST) will cause off-by-one errors. Test it.
3. Final-day completeness. Jan 2 news is only complete after the day ends. Run F8 (final) after that, about 00:30 IST on 3 Jan, with margin before the deadline.
4. Free-tier LLM limits. Daily token caps and requests per minute may block a full run. Measure in F0, cache aggressively, shrink prompts, use a cheaper player model.
5. Model names and availability (creator vs player). Pick in F0 from the key's real model list.
6. Grid search failing for awkward word pools. Fallbacks: more restarts, relax topic quotas, allow more short words, widen the pool. Never relax the checker rules.
7. The "clue contains answer" substring rule (ART inside "start"). Run the real rule on every clue at every level.
8. Player leakage: the LLM knows the world from pretraining, so a headline-only persona may still solve words. Measure with the empty-corpus control and report it.
9. Tiny data in the loop (24 outcomes per round). Noise will dominate; use priors, posterior means, and report honestly.
10. Copyright and repo hygiene. Do not commit article text or caches; commit only code, logs and submission files. Keep short excerpts out of the repo.
11. Live call risk. Everything must run from one command with cached data and be explainable in 30 minutes.
12. Robots.txt and politeness when fetching. Cache, delay, identify yourself.
13. Grid builder on real pools: 8 connected words in a 9x9 may be hard from about 60 news words. F2 must show success rates on real pool sizes before anything depends on it.
14. Passage-only judge can miss context outside the passage. Keep the passage generous around the answer sentence and log judge disagreements.
15. Ban-and-rebuild loops can cost tokens and may not converge. Max 3 loops, log every loop.
16. Day completeness at 00:30 IST: aggregators lag. The completeness sanity check thresholds are guesses; tune them on dev days, not on final days.
17. Token cap may be lower than the plan. F0 must produce a budget plan that fits real caps, and the baseline can be cut to 3 days if needed (say so in the one-pager).
