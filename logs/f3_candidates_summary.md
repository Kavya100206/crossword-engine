# F3 Candidates, Clues & Judge Summary (2026-12-27)

- Usable articles (`min_words=250`): 59 (used 59)
- Raw proposals: 111 -> verified pool: **99**
- Pool by topic: {'current_affairs': 43, 'entertainment': 29, 'sports': 27}
- Pool by tier: {'B': 19, 'H': 80}
- Word length spread: 3:6, 4:14, 5:22, 6:22, 7:18, 8:13, 9:4
- Rejections: {'bad_format': 2, 'duplicate': 8, 'not_in_article': 2}

## Grid benchmark on real LLM pool (5 seeds, >=15 layouts in <10s)

| Quotas | Success | Mean layouts | Min layouts | Mean (s) | Max (s) |
|---|---:|---:|---:|---:|---:|
| none | 5/5 | 15.0 | 15 | 0.03 | 0.034 |
| 3/3/2 | 5/5 | 15.0 | 15 | 0.033 | 0.05 |

## Clues & Judge (8 layout words, 4 direct + 4 indirect; +4 reserves clued)

- Deterministic clue-check failures (across 12 clued words): 0 ({})
- Judge passed: **7/8**

| Answer | Topic | Tier | Style | Supported | Unique | Reason |
|---|---|---|---|---|---|---|
| VAISHALI | sports | H | direct | False | False | Passage says Vaishali was half a point behind leaders, not that she topped day one. |
| KATRA | current_affairs | B | direct | True | True | Passage explicitly mentions two Srinagar‑Katra specials on Dec 26. |
| RAVANA | entertainment | H | direct | True | True | Passage states Ravana received more praise than the hero Rama. |
| TRIBE | sports | H | direct | True | True | Passage describes the Tulalip tribe watching their first scholarship basketball player. |
| SHREYAS | sports | H | indirect | True | True | Passage highlights Captain Shreyas Iyer’s comeback with a no‑look flick. |
| SINGH | current_affairs | H | indirect | True | True | Passage quotes Defence Minister Rajnath Singh praising the Sikh regiment’s battle cry. |
| SHAH | entertainment | H | indirect | True | True | Passage gives the worldwide gross and names Shah Rukh Khan as the box‑office king. |
| QAZI | entertainment | H | indirect | True | True | Passage reports Bigg Boss 20 runner‑up Qazi Touqeer calling himself a ‘Khalnayak’. |

## Token & call usage vs `docs/02_CONTEXT.md`

| Stage | Model | Calls | Tokens | docs/02 plan |
|---|---|---:|---:|---|
| Proposal (answers only) | `openai/gpt-oss-20b` | 7 | 21183 | 6 / ~16k |
| Clue generation (12 words) | `openai/gpt-oss-120b` | 2 | 4419 | 2 / ~6k |
| Judge (8 words, batched) | `openai/gpt-oss-120b` | 1 | 3258 | 1 / ~4.5k |
| **F3 total** | both | **10** | **28860** | 9 / ~26.5k (excl. rebuilds) |
