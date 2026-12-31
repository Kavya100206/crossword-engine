from __future__ import annotations

import json
from pathlib import Path

import pytest

from crossword import grid
from starter.check_puzzle import check as check_puzzle


def _make_candidates(words: list[tuple[str, str]]) -> list[grid.Candidate]:
    return [grid.Candidate(answer=w, topic=t) for w, t in words]


HAND_POOL_1 = _make_candidates(
    [
        ("WICKET", "sports"),
        ("MEDAL", "sports"),
        ("STRIKER", "sports"),
        ("CAPTAIN", "sports"),
        ("INNINGS", "sports"),
        ("BOWLER", "sports"),
        ("TRAILER", "entertainment"),
        ("ALBUM", "entertainment"),
        ("ACTOR", "entertainment"),
        ("SINGER", "entertainment"),
        ("CINEMA", "entertainment"),
        ("CONCERT", "entertainment"),
        ("BUDGET", "current_affairs"),
        ("MERGER", "current_affairs"),
        ("TARIFF", "current_affairs"),
        ("SENATE", "current_affairs"),
        ("MARKET", "current_affairs"),
        ("REFORM", "current_affairs"),
        ("SUMMIT", "current_affairs"),
        ("ENERGY", "current_affairs"),
        ("DERBY", "sports"),
        ("DRAMA", "entertainment"),
        ("RALLY", "current_affairs"),
        ("COURT", "sports"),
        ("OSCAR", "entertainment"),
        ("TRADE", "current_affairs"),
    ]
)

HAND_POOL_2 = _make_candidates(
    [
        ("TEST", "sports"),
        ("MATCH", "sports"),
        ("FINAL", "sports"),
        ("COACH", "sports"),
        ("FIELD", "sports"),
        ("GOALS", "sports"),
        ("SCORE", "sports"),
        ("PITCH", "sports"),
        ("MOVIE", "entertainment"),
        ("STAGE", "entertainment"),
        ("THEME", "entertainment"),
        ("TITLE", "entertainment"),
        ("AWARD", "entertainment"),
        ("AUDIO", "entertainment"),
        ("VIDEO", "entertainment"),
        ("GENRE", "entertainment"),
        ("STATE", "current_affairs"),
        ("TAXES", "current_affairs"),
        ("BANKS", "current_affairs"),
        ("SHARE", "current_affairs"),
        ("CHIPS", "current_affairs"),
        ("LASER", "current_affairs"),
        ("CYBER", "current_affairs"),
        ("POWER", "current_affairs"),
    ]
)

HAND_POOL_3 = _make_candidates(
    [
        ("CRICKET", "sports"),
        ("TENNIS", "sports"),
        ("HOCKEY", "sports"),
        ("BATTER", "sports"),
        ("KEEPER", "sports"),
        ("PLAYER", "sports"),
        ("SERIES", "sports"),
        ("TROPHY", "sports"),
        ("STUDIO", "entertainment"),
        ("CASTING", "entertainment"),
        ("LYRICS", "entertainment"),
        ("MELODY", "entertainment"),
        ("SCREEN", "entertainment"),
        ("SERIAL", "entertainment"),
        ("POSTER", "entertainment"),
        ("FESTIVAL", "entertainment"),
        ("CABINET", "current_affairs"),
        ("ELECTION", "current_affairs"),
        ("MINISTER", "current_affairs"),
        ("ECONOMY", "current_affairs"),
        ("STARTUPS", "current_affairs"),
        ("REVENUE", "current_affairs"),
        ("FINANCE", "current_affairs"),
        ("POLICY", "current_affairs"),
    ]
)


def test_numbering_matches_sample_puzzle() -> None:
    sample = json.loads(Path("starter/sample_puzzle.json").read_text(encoding="utf-8"))
    numbered = grid.extract_grid_words(sample["grid"])
    expected = {w["id"]: (w["direction"], w["row"], w["col"], w["answer"]) for w in sample["words"]}
    assert numbered == expected


def test_build_layouts_on_hand_list_passes_checker() -> None:
    layouts = grid.build_layouts(HAND_POOL_1, k=5, seed=42, time_limit_s=5.0)
    assert len(layouts) == 5
    sigs = {tuple(lay.grid) for lay in layouts}
    assert len(sigs) == 5
    for lay in layouts:
        errs = grid.validate_layout_with_checker(lay, news_date="2026-12-27")
        assert errs == [], f"checker failed: {errs}"


def test_200_seeded_runs_across_3_pools_all_pass_checker() -> None:
    pools = (HAND_POOL_1, HAND_POOL_2, HAND_POOL_3)
    checked = 0
    for seed in range(200):
        pool = pools[seed % len(pools)]
        layouts = grid.build_layouts(pool, k=1, seed=seed, time_limit_s=2.0)
        assert len(layouts) == 1, f"failed on seed={seed}, pool={seed % 3}"
        errs = grid.validate_layout_with_checker(layouts[0], news_date="2026-12-27")
        assert errs == [], f"seed={seed}: {errs}"
        checked += 1
    assert checked == 200


def test_negative_unintended_two_letter_run_rejected() -> None:
    sample = json.loads(Path("starter/sample_puzzle.json").read_text(encoding="utf-8"))
    # Add an adjacent letter creating an unlisted 2-letter run ("TW")
    bad_grid = list(sample["grid"])
    bad_grid[0] = "TA####W##"
    assert not grid.is_valid_grid(bad_grid, expected_words=8)
    bad = dict(sample)
    bad["grid"] = bad_grid
    assert check_puzzle(bad)


def test_negative_disconnected_and_duplicate_rejected() -> None:
    disc = [
        "CAT######",
        "#########",
        "DOG######",
        "#########",
        "HAT######",
        "#########",
        "BAT######",
        "#########",
        "RAT#MAT##",
    ]
    assert not grid.is_valid_grid(disc, expected_words=6)
    dup_pool = _make_candidates(
        [
            ("WICKET", "sports"),
            ("WICKET", "sports"),
            ("ALBUM", "entertainment"),
            ("ACTOR", "entertainment"),
            ("SINGER", "entertainment"),
            ("BUDGET", "current_affairs"),
            ("MERGER", "current_affairs"),
            ("MEDAL", "sports"),
        ]
    )
    # Deduplicated internally -> fewer than 8 unique words -> 0 layouts
    assert grid.build_layouts(dup_pool, k=1, seed=1, time_limit_s=0.5) == []


def test_banned_and_preferred_sets() -> None:
    banned = {"WICKET", "ALBUM", "BUDGET"}
    layouts = grid.build_layouts(HAND_POOL_1, k=5, seed=7, banned=banned, time_limit_s=3.0)
    assert len(layouts) == 5
    for lay in layouts:
        answers = {w.answer for w in lay.words}
        assert not (answers & banned)

    preferred = {"DERBY", "OSCAR", "TARIFF"}
    pref_layouts = grid.build_layouts(HAND_POOL_1, k=5, seed=7, preferred=preferred, time_limit_s=3.0)
    assert len(pref_layouts) == 5
    pref_hits = [len({w.answer for w in lay.words} & preferred) for lay in pref_layouts]
    assert max(pref_hits) >= 2


def test_topic_quota_3_3_2_enforced() -> None:
    quotas = {"sports": 3, "entertainment": 3, "current_affairs": 2}
    layouts = grid.build_layouts(HAND_POOL_1, k=5, seed=13, topic_quotas=quotas, time_limit_s=5.0)
    assert len(layouts) == 5
    for lay in layouts:
        counts: dict[str, int] = {}
        for w in lay.words:
            counts[w.topic] = counts.get(w.topic, 0) + 1
        assert counts == quotas
        assert grid.validate_layout_with_checker(lay, news_date="2026-12-27") == []


def test_conflict_keys_prevent_same_person_or_source() -> None:
    pool = [
        grid.Candidate(answer=c.answer, topic=c.topic, conflict_keys=(f"src:{i}",))
        for i, c in enumerate(HAND_POOL_1)
    ]
    # Force two words to share a conflict key.
    pool[0] = grid.Candidate(answer=pool[0].answer, topic=pool[0].topic, conflict_keys=("person:A_B",))
    pool[1] = grid.Candidate(answer=pool[1].answer, topic=pool[1].topic, conflict_keys=("person:A_B",))
    layouts = grid.build_layouts(pool, k=10, seed=5, time_limit_s=3.0)
    assert len(layouts) == 10
    for lay in layouts:
        ans = {w.answer for w in lay.words}
        assert not ({pool[0].answer, pool[1].answer} <= ans)
