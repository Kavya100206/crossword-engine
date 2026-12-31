# F4 Dev Puzzle Summary (2026-12-27, re-run with pattern gate & strict judge)

- Checker: **PASS** (with plays); pattern consistency: 0 submitted guesses contradict solved crossings
- Judge loops: 3; rejected events: 7
- Player: batched, `THETA=0.5`, model `qwen/qwen3.8-27b` (NOT frozen yet)
- Creator usage: 8 calls / 19725 tokens (`openai/gpt-oss-120b`)
- Player usage: 15 calls / 10655 tokens (`qwen/qwen3.8-27b`)

```text
Puzzle: dev-2026-12-27 (2026-12-27)

Grid:
  # # # # # # # # #
  # # # # # # # # K
  S # # # # # # # O
  I # # V # S H A H
  N A N I # A # # L
  N # # R # I # # I
  E # L A D D U S #
  R # # T # U # R #
  # # # # # L # I #

Clues:
  1D (down, r2c9, 5) entertainment [tier=H, style=direct]: Former Indian captain said stopping our car and frightening our children crosses a line  => KOHLI
  2D (down, r3c1, 6) sports [tier=H, style=direct]: He fell to a shock second-round loss in the Paris heat despite winning the first two sets  => SINNER
  3D (down, r4c4, 5) sports [tier=H, style=direct]: Kohli declined offered official security after fans swarmed his car  => VIRAT
  4A (across, r4c6, 4) entertainment [tier=H, style=direct]: Actor ____ Rukh Khan mentioned in the tweet about the film's controversy  => SHAH
  4D (down, r4c6, 6) current_affairs [tier=B, style=indirect]: He was last heard at noon on Dec 24 before a mine blast  => SAIDUL
  5A (across, r5c1, 4) entertainment [tier=H, style=direct]: Telugu star praised the film as 'worked like magic' in a December X post  => NANI
  6A (across, r7c3, 6) current_affairs [tier=H, style=direct]: Buffer stock of 10 lakh Tirumala-Tirupati sweets cited  => LADDUS
  7D (down, r7c8, 3) sports [tier=H, style=direct]: India face Lanka in third T20I in Pune  => SRI

Sources:
  1D: Why Anushka Sharma and Virat Kohli’s fight for their children’s privacy came to a head in Karnataka | https://indianexpress.com/article/entertainment/bollywood/anushka-sharma-and-virat-kohlis-fight-for-their-childrens-privacy-came-to-a-head-in-karnataka-11022688/ | 2026-12-27
  2D: 2026 Re-imagined: What if Alcaraz and Sinner weren’t injured | https://indianexpress.com/article/sports/tennis/carlos-alcaraz-jannik-sinner-injured-alexander-zverev-no-1-2026-re-imagined-11022464/ | 2026-12-27
  3D: Virat Kohli & family mobbed in Mysuru, SP says ‘police security was declined’ | https://indianexpress.com/article/sports/virat-kohli-children-scared-confused-fans-mob-car-anushka-sharma-11022511/ | 2026-12-27
  4A: King box office collection day 4 Updates: Shah Rukh Khan film earns over Rs 343 crore worldwide | https://indianexpress.com/article/entertainment/bollywood/king-box-office-collection-day-3-shah-rukh-khan-suhana-khan-live-updates-11021954/ | 2026-12-27
  4D: ‘His phone went silent after 6 pm’: Assam family mourns miner killed in Meghalaya blast | https://indianexpress.com/article/india/assam-family-mourns-miner-killed-in-meghalaya-blast-11022165/ | 2026-12-27
  5A: Nani praises Vishnu Vishal, Mamitha Baiju film Irandu Vaanam: ‘Worked like magic’ | https://indianexpress.com/article/entertainment/tamil/nani-praises-vishnu-vishal-mamitha-baiju-film-irandu-vaanam-11022472/ | 2026-12-27
  6A: 10 lakh extra laddus, no VIPs: Tirupati tackles pilgrim rush like never before | https://indianexpress.com/article/india/tirumala-rush-ttd-cancels-vip-darshans-december-27-28-29-halts-queues-ten-lakh-laddus-buffer-stock-11022972/ | 2026-12-27
  7D: India vs Sri Lanka Playing 11, 3rd T20 Match: Gurnoor Brar in line to make T20I debut | https://indianexpress.com/article/sports/cricket/india-vs-sri-lanka-predicted-playing-11-3rd-t20-match-cuttack-11022485/ | 2026-12-27

Persona Results:
  sports_fan: pred=5.40 (P[5-6]=0.60, giveup=0.13) | actual=6/8 gave_up=False
    - 1D: pat='_____' guess='KOHLI' (raw='KOHLI', conf=0.95) -> OK
    - 4A: pat='___H' guess='SHAH' (raw='SHAH', conf=0.99) -> OK
    - 2D: pat='______' guess='SINNER' (raw='SINNER', conf=0.95) -> OK
    - 3D: pat='_____' guess='KOHLI' (raw='KOHLI', conf=0.95) -> MISS
    - 5A: pat='N___' guess='NANI' (raw='NANI', conf=0.95) -> OK
    - 6A: pat='______' guess='LADDUS' (raw='LADDUS', conf=0.85) -> OK
    - 7D: pat='S__' guess='SRI' (raw='SRI', conf=0.95) -> OK
    - 4D: pat='S__D__' guess='SUNDAY' (raw='SUNDAY', conf=0.80) -> MISS
  entertainment_fan: pred=5.34 (P[5-6]=0.67, giveup=0.01) | actual=4/8 gave_up=False
    - 1D: pat='_____' guess='KOHLI' (raw='KOHLI', conf=0.95) -> OK
    - 4A: pat='___H' guess='SHAH' (raw='SHAH', conf=1.00) -> OK
    - 3D: pat='_____' guess='KOHLI' (raw='KOHLI', conf=0.95) -> MISS
    - 5A: pat='____' guess='NANI' (raw='NANI', conf=0.95) -> OK
    - 6A: pat='______' guess='LADDUS' (raw='LADDUS', conf=0.80) -> OK
    - 7D: pat='S__' guess='SLA' (raw='SLA', conf=0.80) -> MISS
    - 2D: pat='__N___' guess='' (raw='', conf=0.00) -> MISS
    - 4D: pat='S__D__' guess='' (raw='', conf=0.00) -> MISS
  current_affairs_fan: pred=5.36 (P[5-6]=0.55, giveup=0.00) | actual=4/8 gave_up=False
    - 3D: pat='_____' guess='KOHLI' (raw='KOHLI', conf=0.95) -> MISS
    - 5A: pat='____' guess='NANI' (raw='NANI', conf=0.95) -> OK
    - 4A: pat='____' guess='SHAH' (raw='SHAH', conf=0.90) -> OK
    - 4D: pat='S_____' guess='SAIDUL' (raw='SAIDUL', conf=0.98) -> OK
    - 1D: pat='__H__' guess='RAHUL' (raw='RAHUL', conf=0.95) -> MISS
    - 6A: pat='___D__' guess='LADDUS' (raw='LADDUS', conf=0.95) -> OK
    - 7D: pat='S__' guess='' (raw='SLA', conf=0.30) -> MISS
    - 2D: pat='__N___' guess='' (raw='', conf=0.00) -> MISS
```
