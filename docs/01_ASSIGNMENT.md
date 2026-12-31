# 01 - Assignment (summary of starter/assignment.pdf) and requirement checklist

Company: dubdub (swipe feed of games, puzzles, trivia). Role: AI Engineer (Intern - Content Engine).
Task: build two agents. A CREATOR makes news crosswords and improves itself using only how a PLAYER plays them.

## Requirements
- R1  Puzzle: 9x9 grid, exactly 8 words, all connected. Every file passes `python starter/check_puzzle.py file.json`. Files that fail are not reviewed.
- R2  Every clue and answer comes from that day's news. Each word has a source (title, real url, published_date equal to the puzzle's news_date).
- R3  Player: three personas play the same puzzle, never see answers, have no memory between puzzles, and never change.
  - sports_fan: reads FULL articles on cricket, football, other sports; headlines only for everything else; gives up after 3 misses in a row.
  - entertainment_fan: full articles on films, music, celebrities; headlines only otherwise; gives up after 4 misses in a row.
  - current_affairs_fan: full articles on politics, business, tech; headlines only otherwise; gives up after 6 misses in a row.
- R4  Target: each persona solves 5 or 6 of the 8 words. Fewer = too hard, more = too easy.
- R5  Loop: 5 rounds, each on a different day's news. After each round the creator, on its own: reads how each persona played, works out what to change, updates itself, creates the next puzzle. ONE command runs all 5 rounds. No hand edits to prompts, code or settings between rounds.
- R6  Final run: the final creator runs on 3 days of news it has not seen, including the day before submission. Output = 3 puzzle files (puzzle_id final-1, final-2, final-3), each with how each persona played.
- R7  Improvement log, written by code: one entry per round with words solved per persona and what the creator changed.
- R8  Repo with the final code and steps to run.
- R9  One page: key choices, what was rejected, what the creator learned, whether it improved, where the player is unlike a real person.
- R10 Email supan@godubdub.com from the address Kavya applied with. Subject exactly: "Crossword Assignment - Kavya Raghavendran". Include repo link, 3 puzzle files, improvement log, one page.

They will judge: how the creator works and improves itself; tools/models/algorithms chosen and why; whether the improvement is real; whether they would enjoy playing the puzzles.

## Checker gotchas (read from starter/check_puzzle.py; reuse its logic, do not reimplement differently)
- Grid: 9 strings of 9 characters, A-Z or #.
- Every maximal run of 2 or more letters, across or down, is a word and must be listed. There must be exactly 8 words in total. So no accidental 2-letter runs and no unintended adjacencies.
- Answers are at least 3 letters, unique, A-Z only. Max 9 letters because the grid is 9 wide.
- Ids use standard crossword numbering: scan rows top to bottom, left to right; a cell gets the next number if an across word or a down word starts there. Id = number + "A" or "D". row and col start at 1.
- All letter cells must be connected (4-neighbour).
- "Clue contains the answer" test: lowercases the clue, removes every non-letter, and checks whether the answer is a SUBSTRING. So the clue "Start of the season" contains the answer ART (stART). Test clues with the checker's own logic.
- topic is one of sports, entertainment, current_affairs, other. source.url must start with http. source.published_date must equal news_date.
- plays: exactly one play per persona. For each persona the attempts are replayed: a miss is a wrong guess or an empty guess ""; a correct guess resets the miss streak. If the streak reaches the limit the persona must STOP (no more attempts). gave_up must equal (final streak >= limit). words_solved must equal the number of distinct words guessed exactly right.
- Trick for testing grids alone: a play with attempts [] , gave_up false, words_solved 0 passes for each persona.
