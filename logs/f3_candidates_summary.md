# F3 Updated Summary: Body-Only Passages & Evidence Gate (2026-12-27)

## Body-only candidate pool (`min_words=250`)
- Previous pool: 99 -> Body-only pool: **98** (`headline_only` rejected: 1)
- Tier B by topic: `current_affairs`: B=9 / H=34 (43); `entertainment`: B=4 / H=25 (29); `sports`: B=6 / H=20 (26) -> total **B=19 / H=79**

## Re-judge of original 8 words + 3 replacements (`openai/gpt-oss-120b`, 5 live calls / 11,850 tokens, <= 6 cap)

| Word | Stage | Verdict | Deterministic check | `sup/uniq/ev_ok` | Evidence sentence |
|---|---|---|---|---|---|
| `VAISHALI` | orig | PASS (LLM variance! clue says "topped" vs "behind") | ok | T/T/T | Vaishali Rameshbabu and Vantika Agrawal ended the first day of the FIDE World Rapid Championship in Istanbul half a point behind the four leaders in the women's section who ended with four points from four rounds. |
| `KATRA` | orig | PASS | ok | T/T/T | including two Srinagar-Katra specials on December 26 and five Srinagar-Katra specials on December 27," a senior Railway official said |
| `RAVANA` | orig | PASS | ok | T/T/T | He claimed that the "Kalyug is still here" as Ravana got more attention and appreciation than the protagonist Rama, played by Ranbir Kapoor in the film. |
| `TRIBE` | orig | PASS | ok | T/T/T | now playing basketball professionally in Europe after becoming the first member of his tribe to earn a scholarship for the sport's most prestigious college programme in the USA. |
| `SHREYAS` | orig | **FAIL** | ok | F/F/T | *(none)* |
| `SINGH` | orig | **FAIL** | ok | F/F/T | *(none)* |
| `SHAH` | orig | **FAIL (code check)** | meta name wordplay | T/T/T (judge missed!) | According to the makers, the Shah Rukh-Suhana Khan-starrer has grossed Rs 343.77 crore worldwide. |
| `QAZI` | orig | **FAIL (code gate)** | ok | T/T/F (ellipsis) | Qazi Touqeer ... captioned it as "Nayak nahi, Khalnayak hain hum!" |
| `VANTIKA` | repl | PASS | ok | T/T/T | Elsewhere, Vantika was the standout star for India on Saturday. |
| `DURGA` | repl | **FAIL** | ok | F/F/T | action sequence set in a Durga Puja pandal in Kolkata. |
| `PANDAL` | repl | PASS | ok | T/T/T | action sequence set in a Durga Puja pandal in Kolkata. |

- Total running LLM usage: 22 live calls / 41,238 tokens of ~850k plan.
- `THETA = 0.5` recorded in `config.toml` before any player run.
