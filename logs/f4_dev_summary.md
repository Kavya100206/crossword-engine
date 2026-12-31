# F4 Dev Puzzle Summary (2026-12-27)

- Checker: **PASS** (with plays); cached replay: identical, 0 live calls
- Judge loops: 3; rejected events: 9
- Player: batched, `THETA=0.5`, model `qwen/qwen3.8-27b` (NOT frozen yet — awaiting approved F4)
- Creator usage: 8 calls / 17070 tokens (`openai/gpt-oss-120b`)
- Player usage: 15 calls / 10324 tokens (`qwen/qwen3.8-27b`)
- Dual-judge `VAISHALI` test on `gpt-oss-20b`: did NOT catch false pass (1 call / 737 tok) -> dropped second vote (known LLM-judge limit).

```text
Puzzle: dev-2026-12-27 (2026-12-27)

Grid:
  # # # # # # # # I
  # # # # # S # # N
  # # R I C H A R D
  M # # # # A # # I
  A # S I K H # # A
  R # # # A # # # #
  V I R A T # # # #
  E # # # R # # # #
  L # # J A Z Z # #

Clues:
  1D (down, r1c9, 5) sports [tier=H, style=direct]: hosts have sealed yet another T20I series win at home ahead of the third match in Pune  => INDIA
  2D (down, r2c6, 4) entertainment [tier=H, style=direct]: Actor whose King box office fell after a 20% drop on Saturday  => SHAH
  3A (across, r3c3, 7) sports [tier=B, style=direct]: ECB chief executive questioned PSL's big-spending sustainability  => RICHARD
  4D (down, r4c1, 6) entertainment [tier=H, style=indirect]: studio behind Avengers Doomsday, which dropped Jonathan Majors after his interview  => MARVEL
  5A (across, r5c3, 4) current_affairs [tier=H, style=direct]: Defence Minister praised this community's bravery across Army, Air Force and Navy  => SIKH
  6D (down, r5c5, 5) current_affairs [tier=B, style=indirect]: special trains ran from Srinagar to the pilgrimage town at the valley's southern end  => KATRA
  7A (across, r7c1, 5) sports [tier=H, style=direct]: cricketer who rejected an official security escort after fans swarmed his car  => VIRAT
  8A (across, r9c4, 4) entertainment [tier=H, style=direct]: Maxi ___ delivers the spoken part in Faithless' radio edit of "Insomnia"  => JAZZ

Sources:
  1D: India vs Sri Lanka Playing 11, 3rd T20 Match: Gurnoor Brar in line to make T20I debut | https://indianexpress.com/article/sports/cricket/india-vs-sri-lanka-predicted-playing-11-3rd-t20-match-cuttack-11022485/ | 2026-12-27
  2D: King box office collection day 4 Updates: Shah Rukh Khan film earns over Rs 343 crore worldwide | https://indianexpress.com/article/entertainment/bollywood/king-box-office-collection-day-3-shah-rukh-khan-suhana-khan-live-updates-11021954/ | 2026-12-27
  3A: ‘No idea how Pakistan is funding that’: ECB chief on PSL’s spending spree | https://indianexpress.com/article/sports/cricket/psl-spending-spree-ecb-chief-richard-gould-ipl-pakistan-india-11022843/ | 2026-12-27
  4D: Avengers Doomsday Box Office Collection Day 10 Updates: Marvel film grosses over Rs 567 crore in India | https://indianexpress.com/article/entertainment/hollywood/avengers-doomsday-box-office-collection-day-10-live-updates-india-worldwide-11022398/ | 2026-12-27
  5A: ‘Unparalleled courage’: Rajnath Singh lauds Sikh community’s contribution to nation’s defence | https://indianexpress.com/article/india/rajnath-singh-lauds-sikh-community-contribution-to-defence-11022229/ | 2026-12-27
  6D: Railways steps in with 7 specials as J-K snowfall hits air, road traffic | https://indianexpress.com/article/business/amid-heavy-snowfall-in-kashmir-railways-steps-in-and-runs-7-special-trains-11023012/ | 2026-12-27
  7A: Virat Kohli & family mobbed in Mysuru, SP says ‘police security was declined’ | https://indianexpress.com/article/sports/virat-kohli-children-scared-confused-fans-mob-car-anushka-sharma-11022511/ | 2026-12-27
  8A: ‘There’s nothing wrong with jazz – I’m just not clever enough to understand it’: Jodie Whittaker’s honest playlist | https://www.theguardian.com/music/2026/dec/27/jodie-whittaker-honest-playlist-kylie-minogue-alanis-morissette-rihanna | 2026-12-27

Persona Results:
  sports_fan: pred=5.27 (P[5-6]=0.61, giveup=0.17) | actual=4/8 gave_up=True
    - 1D: guess='INDIA' (raw='INDIA', conf=0.95) -> OK
    - 4D: guess='MARVEL' (raw='MARVEL', conf=0.95) -> OK
    - 7A: guess='VIRAT' (raw='VIRAT', conf=0.99) -> OK
    - 5A: guess='SIKH' (raw='SIKH', conf=0.95) -> OK
    - 3A: guess='GOULDED' (raw='GOULDED', conf=0.90) -> MISS
    - 6D: guess='' (raw='KATHA', conf=0.20) -> MISS
    - 2D: guess='' (raw='SRKH', conf=0.10) -> MISS
  entertainment_fan: pred=5.39 (P[5-6]=0.62, giveup=0.03) | actual=5/8 gave_up=False
    - 4D: guess='MARVEL' (raw='MARVEL', conf=0.99) -> OK
    - 8A: guess='JAZZ' (raw='JAZZ', conf=0.99) -> OK
    - 2D: guess='KING' (raw='KING', conf=0.98) -> MISS
    - 1D: guess='INDIA' (raw='INDIA', conf=0.95) -> OK
    - 3A: guess='HARDING' (raw='HARDING', conf=0.95) -> MISS
    - 5A: guess='SIKH' (raw='SIKH', conf=0.95) -> OK
    - 7A: guess='VIRAT' (raw='VIRAT', conf=0.95) -> OK
    - 6D: guess='' (raw='', conf=0.00) -> MISS
  current_affairs_fan: pred=5.25 (P[5-6]=0.59, giveup=0.00) | actual=4/8 gave_up=False
    - 1D: guess='INDIA' (raw='INDIA', conf=0.95) -> OK
    - 3A: guess='CRICKET' (raw='CRICKET', conf=0.95) -> MISS
    - 5A: guess='SIKH' (raw='SIKH', conf=0.95) -> OK
    - 6D: guess='KATRA' (raw='KATRA', conf=0.95) -> OK
    - 7A: guess='KOHLI' (raw='KOHLI', conf=0.95) -> MISS
    - 2D: guess='SRKH' (raw='SRKH', conf=0.90) -> MISS
    - 4D: guess='MARVEL' (raw='MARVEL', conf=0.90) -> OK
    - 8A: guess='' (raw='MAXI', conf=0.00) -> MISS
```
