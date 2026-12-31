# F1 News Ingestion Summary (2026-12-31)

Providers: direct publisher RSS (`indianexpress`, `guardian`, `bbc`, `thehindu`) with built-in section topics (0 LLM tokens), `trafilatura` full-text extraction, `robots.txt` respected, cached under `data/news_cache/`.
Dropped/fallback: Google News RSS returned opaque redirect links; GDELT DOC 2.0 returned HTTP 429 on first request.

## Dev days + spare yesterday (400 vs 250 minimum words)

| date | min=400 tot (spo/ent/ca, >18 IST) | min=250 tot (spo/ent/ca, >18 IST) | IST verified | Complete |
|---|---|---|---|---|
| 2026-12-25 (dev) | 47 (8/22/17, 12) | 59 (13/22/24, 13) | 100% | yes |
| 2026-12-26 (dev) | 51 (8/21/22, 14) | 62 (13/24/25, 16) | 100% | yes |
| 2026-12-27 (dev) | 51 (13/19/19, 11) | 59 (15/20/24, 13) | 100% | yes |
| 2026-12-28 (dev) | 50 (12/19/19, 24) | 72 (24/24/24, 38) | 100% | yes |
| 2026-12-29 (dev) | 56 (18/18/20, 26) | 71 (23/24/24, 34) | 100% | yes |
| 2026-12-30 (spare, just ended) | 55 (15/21/19, 35) | 73 (25/24/24, 46) | 100% | yes |

## Final days (metadata only; articles NOT fetched or read)

| date | feed items seen | Complete | Reason |
|---|---:|---|---|
| 2026-12-31 | 228 | no | not ended + 30 min (ready 2027-01-01T00:30+05:30) |
| 2027-01-01 | 0 | no | not ended + 30 min (ready 2027-01-02T00:30+05:30) |
| 2027-01-02 | 0 | no | not ended + 30 min (ready 2027-01-03T00:30+05:30) |

## Recommendation (using dev days only)

Recommend `min_words = 250`: dev-day totals rise from 47-56 (mean 51.0, `sports` floor at 8 on Dec 25-26) to 59-72 (mean 64.6, `sports` 13-24), adding stronger margin and publisher diversity (`thehindu` rises from 7-8 to 14-19 on Dec 28-29).
