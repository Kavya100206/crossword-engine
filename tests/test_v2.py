from __future__ import annotations

from pathlib import Path

from crossword import candidates, creator, grid, model


def _sample_cand(answer: str = "KATRA", topic: str = "current_affairs") -> candidates.WordCandidate:
    return candidates.WordCandidate(
        answer=answer,
        topic=topic,
        article_id=f"a-{answer}",
        source_title=f"Railways runs specials to {answer.title()}",
        source_url=f"https://example.com/{answer.lower()}",
        published_date="2026-12-28",
        tier="H",
        article_len=300,
        freq_in_day=1,
        passage=f"Railways arranged seven special trains involving {answer.title()} on December 28.",
    )


def test_help_level_0_matches_exact_v1_prompt() -> None:
    cand = _sample_cand()
    p0 = candidates.build_clue_prompt([(cand, "indirect")], help_level=0)
    assert "Help level" not in p0
    assert "headline:" not in p0
    assert "style: indirect" in p0
    assert "using ONLY the given body passage." in p0


def test_help_level_1_and_2_prompts_force_direct_and_anchor() -> None:
    cand = _sample_cand()
    p1 = candidates.build_clue_prompt([(cand, "indirect")], help_level=1)
    assert "Help level 1:" in p1
    assert "Help level 2:" not in p1
    assert "named person, team, place, or event" in p1
    assert "style: direct" in p1
    assert f"headline: {cand.source_title}" in p1

    p2 = candidates.build_clue_prompt([(cand, "indirect")], help_level=2)
    assert "Help level 1:" in p2
    assert "Help level 2:" in p2
    assert "plain everyday description" in p2
    assert "style: direct" in p2


def test_update_help_level_rules_and_plain_reason() -> None:
    dm0 = model.default_model()
    assert dm0.policy.help_level == 0

    # Mean = 4.0 (< 5.0) -> 0 -> 1
    dm1, r1 = model.update_help_level(dm0, {"sports_fan": 4, "entertainment_fan": 4, "current_affairs_fan": 4})
    assert dm1.policy.help_level == 1
    assert dm0.policy.help_level == 0  # original untouched
    assert "0 -> 1" in r1 and "< 5.0" in r1

    # Mean = 4.67 (< 5.0) -> 1 -> 2
    dm2, r2 = model.update_help_level(dm1, {"sports_fan": 5, "entertainment_fan": 4, "current_affairs_fan": 5})
    assert dm2.policy.help_level == 2
    assert "1 -> 2" in r2

    # Capped at 2
    dm2b, _ = model.update_help_level(dm2, {"sports_fan": 3, "entertainment_fan": 3, "current_affairs_fan": 3})
    assert dm2b.policy.help_level == 2

    # In [5, 6] -> unchanged
    dm_same, r_same = model.update_help_level(dm1, {"sports_fan": 5, "entertainment_fan": 5, "current_affairs_fan": 6})
    assert dm_same.policy.help_level == 1
    assert "kept help_level at 1" in r_same

    # Mean = 6.33 (> 6.0) -> 2 -> 1 -> 0, floored at 0
    dm_dn1, r_dn1 = model.update_help_level(dm2, {"sports_fan": 6, "entertainment_fan": 7, "current_affairs_fan": 6})
    assert dm_dn1.policy.help_level == 1
    assert "2 -> 1" in r_dn1 and "> 6.0" in r_dn1
    dm_dn0, _ = model.update_help_level(dm_dn1, {"sports_fan": 7, "entertainment_fan": 6, "current_affairs_fan": 6})
    assert dm_dn0.policy.help_level == 0
    dm_floor, _ = model.update_help_level(dm_dn0, {"sports_fan": 8, "entertainment_fan": 8, "current_affairs_fan": 8})
    assert dm_floor.policy.help_level == 0


def test_creator_forces_direct_only_at_help_levels_1_and_2() -> None:
    words = [
        ("WICKET", "sports"), ("MEDAL", "sports"), ("STRIKER", "sports"), ("CAPTAIN", "sports"),
        ("ALBUM", "entertainment"), ("ACTOR", "entertainment"), ("SINGER", "entertainment"), ("CINEMA", "entertainment"),
        ("BUDGET", "current_affairs"), ("MERGER", "current_affairs"), ("TARIFF", "current_affairs"), ("SENATE", "current_affairs"),
    ]
    pool = [_sample_cand(w, t) for w, t in words]
    by_ans = {c.answer: c for c in pool}
    lays = grid.build_layouts([c.to_grid_candidate() for c in pool], k=3, seed=42, time_limit_s=2.0)

    for lvl in (1, 2):
        dm = model.default_model()
        dm.policy.help_level = lvl
        _, styles, _ = creator.choose_layout_and_styles(lays, by_ans, dm, seed=42, n_runs=60)
        assert set(styles.values()) == {"direct"}


def test_policy_round_trip_preserves_v1_when_zero(tmp_path: Path) -> None:
    dm0 = model.default_model()
    dm0.save(tmp_path / "r0")
    raw0 = (tmp_path / "r0" / "policy.json").read_text(encoding="utf-8")
    assert "help_level" not in raw0
    assert model.DifficultyModel.load(tmp_path / "r0").policy.help_level == 0

    dm1 = model.default_model()
    dm1.policy.help_level = 1
    dm1.save(tmp_path / "r1")
    loaded1 = model.DifficultyModel.load(tmp_path / "r1")
    assert loaded1.policy.help_level == 1
