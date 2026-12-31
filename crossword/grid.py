from __future__ import annotations

import random
import re
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Sequence

from starter.check_puzzle import LIMIT, SIZE, TOPICS, WORDS, check as check_puzzle

EMPTY = "#"
MIN_LEN = 3
MAX_LEN = SIZE


@dataclass(frozen=True)
class Candidate:
    answer: str
    topic: str = "other"
    meta: dict | None = None
    conflict_keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlacedWord:
    id: str
    direction: str  # "across" or "down"
    row: int  # 1-indexed
    col: int  # 1-indexed
    answer: str
    topic: str
    meta: dict | None = None


@dataclass(frozen=True)
class Layout:
    grid: tuple[str, ...]
    words: tuple[PlacedWord, ...]
    interlocks: int

    def signature(self) -> tuple[str, ...]:
        return self.grid


def _clean_pool(
    candidates: Sequence[Candidate],
    banned: set[str] | None,
) -> list[Candidate]:
    ban_upper = {w.upper() for w in (banned or set())}
    seen: set[str] = set()
    cleaned: list[Candidate] = []
    for c in candidates:
        ans = c.answer.upper().strip()
        if ans in ban_upper or ans in seen:
            continue
        if not (MIN_LEN <= len(ans) <= MAX_LEN):
            continue
        if not re.fullmatch(r"[A-Z]+", ans):
            continue
        topic = c.topic if c.topic in TOPICS else "other"
        seen.add(ans)
        cleaned.append(Candidate(answer=ans, topic=topic, meta=c.meta, conflict_keys=c.conflict_keys))
    return cleaned


def extract_grid_words(grid_rows: Sequence[str]) -> dict[str, tuple[str, int, int, str]]:
    """Standard crossword numbering matching starter/check_puzzle.py."""
    at = lambda r, c: grid_rows[r][c] if 0 <= r < SIZE and 0 <= c < SIZE else EMPTY
    runs: dict[str, tuple[str, int, int, str]] = {}
    num = 0
    for r in range(SIZE):
        for c in range(SIZE):
            if at(r, c) == EMPTY:
                continue
            starts = []
            for direction, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if at(r - dr, c - dc) == EMPTY and at(r + dr, c + dc) != EMPTY:
                    word = ""
                    y, x = r, c
                    while at(y, x) != EMPTY:
                        word += at(y, x)
                        y += dr
                        x += dc
                    starts.append((direction, word))
            if starts:
                num += 1
                for direction, word in starts:
                    runs[f"{num}{direction[0].upper()}"] = (direction, r + 1, c + 1, word)
    return runs


def is_valid_grid(grid_rows: Sequence[str], expected_words: int = WORDS) -> bool:
    if len(grid_rows) != SIZE or any(len(r) != SIZE or not re.fullmatch(r"[A-Z#]+", r) for r in grid_rows):
        return False
    runs = extract_grid_words(grid_rows)
    if len(runs) != expected_words:
        return False
    answers = [v[3] for v in runs.values()]
    if len(set(answers)) != len(answers) or any(len(a) < MIN_LEN for a in answers):
        return False
    cells = {(r, c) for r in range(SIZE) for c in range(SIZE) if grid_rows[r][c] != EMPTY}
    if not cells:
        return False
    seen: set[tuple[int, int]] = set()
    todo = [next(iter(cells))]
    while todo:
        r, c = todo.pop()
        if (r, c) in seen or (r, c) not in cells:
            continue
        seen.add((r, c))
        todo.extend(((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)))
    return seen == cells


def layout_to_checker_puzzle(layout: Layout, news_date: str = "2026-12-27") -> dict:
    """Wrap a layout with dummy clues and empty plays for starter/check_puzzle.py."""
    words_json = [
        {
            "id": w.id,
            "direction": w.direction,
            "row": w.row,
            "col": w.col,
            "answer": w.answer,
            "clue": "Placeholder description for layout verification",
            "topic": w.topic if w.topic in TOPICS else "other",
            "source": {
                "title": "Placeholder source title",
                "url": "https://example.com/placeholder",
                "published_date": news_date,
            },
        }
        for w in layout.words
    ]
    plays = [
        {"persona": persona, "attempts": [], "gave_up": False, "words_solved": 0}
        for persona in sorted(LIMIT)
    ]
    return {
        "puzzle_id": "grid-check",
        "news_date": news_date,
        "grid": list(layout.grid),
        "words": words_json,
        "plays": plays,
    }


def validate_layout_with_checker(layout: Layout, news_date: str = "2026-12-27") -> list[str]:
    return check_puzzle(layout_to_checker_puzzle(layout, news_date=news_date))


def _can_place(
    board: list[list[str]],
    word: str,
    r: int,
    c: int,
    direction: str,
    require_crossing: bool,
) -> tuple[bool, int, list[tuple[int, int]]]:
    dr, dc = (0, 1) if direction == "across" else (1, 0)
    length = len(word)
    end_r = r + (length - 1) * dr
    end_c = c + (length - 1) * dc
    if r < 0 or c < 0 or end_r >= SIZE or end_c >= SIZE:
        return False, 0, []

    # Before and after cells must be empty or off-grid.
    br, bc = r - dr, c - dc
    if 0 <= br < SIZE and 0 <= bc < SIZE and board[br][bc] != EMPTY:
        return False, 0, []
    ar, ac = r + length * dr, c + length * dc
    if 0 <= ar < SIZE and 0 <= ac < SIZE and board[ar][ac] != EMPTY:
        return False, 0, []

    crossings = 0
    prev_occupied = False
    new_cells: list[tuple[int, int]] = []
    for i, ch in enumerate(word):
        y, x = r + i * dr, c + i * dc
        cell = board[y][x]
        if cell == EMPTY:
            prev_occupied = False
            # Perpendicular neighbors must be empty for every NEW cell.
            p1r, p1c = y - dc, x - dr
            if 0 <= p1r < SIZE and 0 <= p1c < SIZE and board[p1r][p1c] != EMPTY:
                return False, 0, []
            p2r, p2c = y + dc, x + dr
            if 0 <= p2r < SIZE and 0 <= p2c < SIZE and board[p2r][p2c] != EMPTY:
                return False, 0, []
            new_cells.append((y, x))
        else:
            if cell != ch or prev_occupied:
                return False, 0, []
            prev_occupied = True
            crossings += 1

    if require_crossing and crossings < 1:
        return False, 0, []
    return True, crossings, new_cells


def _build_layout_object(
    board: list[list[str]],
    placed_by_answer: dict[str, Candidate],
    interlocks: int,
) -> Layout | None:
    rows = tuple("".join(row) for row in board)
    if not is_valid_grid(rows, expected_words=WORDS):
        return None
    runs = extract_grid_words(rows)
    words: list[PlacedWord] = []
    for wid, (direction, row, col, answer) in sorted(runs.items(), key=lambda kv: (int(kv[0][:-1]), kv[0][-1])):
        cand = placed_by_answer.get(answer)
        if cand is None:
            return None
        words.append(
            PlacedWord(
                id=wid,
                direction=direction,
                row=row,
                col=col,
                answer=answer,
                topic=cand.topic,
                meta=cand.meta,
            )
        )
    lay = Layout(grid=rows, words=tuple(words), interlocks=interlocks)
    if validate_layout_with_checker(lay):
        return None
    return lay


def build_layouts(
    candidates: Sequence[Candidate],
    k: int = 15,
    seed: int = 42,
    time_limit_s: float = 3.0,
    banned: set[str] | None = None,
    preferred: set[str] | None = None,
    topic_quotas: dict[str, int] | None = None,
    num_words: int = WORDS,
) -> list[Layout]:
    """Generate up to k distinct valid 9x9 8-word crossword layouts."""
    pool = _clean_pool(candidates, banned=banned)
    if len(pool) < num_words:
        return []

    strict_quotas = bool(topic_quotas) and sum(topic_quotas.values()) == num_words
    if strict_quotas and topic_quotas is not None:
        avail: dict[str, int] = defaultdict(int)
        for c in pool:
            avail[c.topic] += 1
        for topic, need in topic_quotas.items():
            if avail.get(topic, 0) < need:
                return []

    pref_upper = {w.upper() for w in (preferred or set())}
    letter_index: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for idx, c in enumerate(pool):
        for pos, ch in enumerate(c.answer):
            letter_index[ch].append((idx, pos))

    rng = random.Random(seed)
    deadline = time.monotonic() + time_limit_s
    layouts: list[Layout] = []
    seen_sigs: set[tuple[str, ...]] = set()
    start_order = list(range(len(pool)))

    def topic_allowed(topic: str, topic_counts: dict[str, int]) -> bool:
        if not topic_quotas:
            return True
        if strict_quotas:
            return topic_counts.get(topic, 0) < topic_quotas.get(topic, 0)
        limit = topic_quotas.get(topic)
        return True if limit is None else topic_counts.get(topic, 0) < limit

    def candidate_weight(idx: int, crossings: int, topic_counts: dict[str, int]) -> float:
        c = pool[idx]
        w = rng.random()
        if c.answer in pref_upper:
            w += 3.0
        if topic_quotas and c.topic in topic_quotas:
            need = topic_quotas[c.topic] - topic_counts.get(c.topic, 0)
            if need > 0:
                w += 1.0
        # Slight preference for moderate lengths (4-7) and multi-crossings.
        if 4 <= len(c.answer) <= 7:
            w += 0.4
        if crossings > 1:
            w += 0.35
        return w

    def collect_moves(
        board: list[list[str]],
        used: set[int],
        used_conflicts: set[str],
        placed_cells: list[tuple[int, int, str]],
        topic_counts: dict[str, int],
        max_moves: int = 36,
    ) -> list[tuple[float, int, int, int, str, int, list[tuple[int, int]]]]:
        # Check open cells in shuffled order so restarts explore diverse layouts.
        cell_order = list(placed_cells)
        rng.shuffle(cell_order)
        seen_move: set[tuple[int, int, int, str]] = set()
        moves: list[tuple[float, int, int, int, str, int, list[tuple[int, int]]]] = []
        for r, c, ch in cell_order:
            has_h = (c > 0 and board[r][c - 1] != EMPTY) or (c + 1 < SIZE and board[r][c + 1] != EMPTY)
            has_v = (r > 0 and board[r - 1][c] != EMPTY) or (r + 1 < SIZE and board[r + 1][c] != EMPTY)
            if has_h and has_v:
                continue
            direction = "down" if has_h else "across"
            dr, dc = (1, 0) if direction == "down" else (0, 1)
            entries = letter_index.get(ch, [])
            if len(entries) > 40:
                entries = rng.sample(entries, 40)
            for idx, pos in entries:
                if idx in used:
                    continue
                cand = pool[idx]
                if cand.conflict_keys and any(ck in used_conflicts for ck in cand.conflict_keys):
                    continue
                if not topic_allowed(cand.topic, topic_counts):
                    continue
                sr, sc = r - pos * dr, c - pos * dc
                mkey = (idx, sr, sc, direction)
                if mkey in seen_move:
                    continue
                ok, crossings, new_cells = _can_place(board, cand.answer, sr, sc, direction, require_crossing=True)
                if not ok:
                    continue
                seen_move.add(mkey)
                score = candidate_weight(idx, crossings, topic_counts)
                moves.append((score, idx, sr, sc, direction, crossings, new_cells))
        moves.sort(key=lambda m: -m[0])
        return moves[:max_moves]

    def dfs(
        board: list[list[str]],
        used: set[int],
        used_conflicts: set[str],
        placed_cells: list[tuple[int, int, str]],
        placed_by_answer: dict[str, Candidate],
        topic_counts: dict[str, int],
        interlocks: int,
        nodes_left: list[int],
    ) -> Layout | None:
        if len(used) == num_words:
            return _build_layout_object(board, placed_by_answer, interlocks)
        if nodes_left[0] <= 0 or time.monotonic() >= deadline:
            return None
        nodes_left[0] -= 1

        moves = collect_moves(board, used, used_conflicts, placed_cells, topic_counts)
        if not moves:
            return None
        for _, idx, sr, sc, direction, crossings, new_cells in moves[:8]:
            cand = pool[idx]
            added_conflicts = [ck for ck in cand.conflict_keys if ck not in used_conflicts]
            for ck in added_conflicts:
                used_conflicts.add(ck)
            for y, x in new_cells:
                offset = (x - sc) if direction == "across" else (y - sr)
                board[y][x] = cand.answer[offset]
                placed_cells.append((y, x, cand.answer[offset]))
            used.add(idx)
            placed_by_answer[cand.answer] = cand
            topic_counts[cand.topic] = topic_counts.get(cand.topic, 0) + 1

            found = dfs(
                board,
                used,
                used_conflicts,
                placed_cells,
                placed_by_answer,
                topic_counts,
                interlocks + crossings,
                nodes_left,
            )
            if found is not None and found.signature() not in seen_sigs:
                return found

            topic_counts[cand.topic] -= 1
            del placed_by_answer[cand.answer]
            used.remove(idx)
            for ck in added_conflicts:
                used_conflicts.remove(ck)
            for _ in new_cells:
                y, x, _ = placed_cells.pop()
                board[y][x] = EMPTY
        return None

    restarts = 0
    while len(layouts) < k and time.monotonic() < deadline:
        restarts += 1
        # Prioritize preferred words sometimes, otherwise cycle through pool.
        if pref_upper and restarts % 2 == 1:
            pref_indices = [i for i, c in enumerate(pool) if c.answer in pref_upper]
            first_idx = rng.choice(pref_indices) if pref_indices else rng.choice(start_order)
        else:
            first_idx = start_order[(restarts - 1) % len(start_order)]
            if restarts % len(start_order) == 0:
                rng.shuffle(start_order)

        first = pool[first_idx]
        if not topic_allowed(first.topic, {}):
            continue
        direction = "across" if rng.random() < 0.5 else "down"
        max_start = SIZE - len(first.answer)
        if direction == "across":
            r = rng.randint(1, SIZE - 2) if SIZE >= 5 else rng.randint(0, SIZE - 1)
            c = rng.randint(0, max_start)
        else:
            r = rng.randint(0, max_start)
            c = rng.randint(1, SIZE - 2) if SIZE >= 5 else rng.randint(0, SIZE - 1)

        board = [[EMPTY for _ in range(SIZE)] for _ in range(SIZE)]
        ok, _, new_cells = _can_place(board, first.answer, r, c, direction, require_crossing=False)
        if not ok:
            continue
        placed_cells: list[tuple[int, int, str]] = []
        for y, x in new_cells:
            offset = (x - c) if direction == "across" else (y - r)
            board[y][x] = first.answer[offset]
            placed_cells.append((y, x, first.answer[offset]))

        found = dfs(
            board=board,
            used={first_idx},
            used_conflicts=set(first.conflict_keys),
            placed_cells=placed_cells,
            placed_by_answer={first.answer: first},
            topic_counts={first.topic: 1},
            interlocks=0,
            nodes_left=[45],
        )
        if found is not None and found.signature() not in seen_sigs:
            seen_sigs.add(found.signature())
            layouts.append(found)

    return layouts
