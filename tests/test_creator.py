from __future__ import annotations

from pathlib import Path

from crossword import candidates, creator, grid, model
from starter.check_puzzle import check as check_puzzle


def test_difficulty_model_has_8_cells_and_round_trips(tmp_path: Path) -> None:
    dm = model.default_model()
    assert len(dm.cells) == 8
    for exp in ("own", "other"):
        for tier in ("H", "B"):
            d_mean = dm.prob(exp, tier, "direct")
            i_mean = dm.prob(exp, tier, "indirect")
            assert d_mean > i_mean
    dm.save(tmp_path / "round_0")
    loaded = model.DifficultyModel.load(tmp_path / "round_0")
    assert loaded.to_dict() == dm.to_dict()


def test_monte_carlo_simulator_responds_to_probabilities() -> None:
    dm = model.default_model()
    easy = model.simulate_persona([0.92] * 8, limit=3, seed=42, n_runs=500)
    hard = model.simulate_persona([0.25] * 8, limit=3, seed=42, n_runs=500)
    mid = model.simulate_persona([0.75] * 8, limit=3, seed=42, n_runs=500)
    assert easy["mean_solves"] > mid["mean_solves"] > hard["mean_solves"]
    assert hard["gave_up_rate"] > easy["gave_up_rate"]
    assert 0.0 <= mid["p_in_band"] <= 1.0
    assert dm.cell_key("sports_fan", "sports", "H", "direct") == "own|H|direct"
    assert dm.cell_key("sports_fan", "entertainment", "B", "indirect") == "other|B|indirect"
    assert dm.cell_key("sports_fan", "other", "H", "direct") == "other|H|direct"


def test_creator_selects_layout_styles_and_renders_plain_text() -> None:
    words = [
        ("WICKET", "sports", "H"),
        ("MEDAL", "sports", "H"),
        ("STRIKER", "sports", "B"),
        ("CAPTAIN", "sports", "H"),
        ("ALBUM", "entertainment", "H"),
        ("ACTOR", "entertainment", "B"),
        ("SINGER", "entertainment", "H"),
        ("CINEMA", "entertainment", "H"),
        ("BUDGET", "current_affairs", "H"),
        ("MERGER", "current_affairs", "B"),
        ("TARIFF", "current_affairs", "H"),
        ("SENATE", "current_affairs", "H"),
    ]
    pool = [
        candidates.WordCandidate(
            answer=w,
            topic=t,
            article_id=f"a-{w}",
            source_title=f"Title for {w}",
            source_url=f"https://example.com/{w.lower()}",
            published_date="2026-12-27",
            tier=tier,
            article_len=350,
            freq_in_day=1,
            passage=f"Body passage clearly mentioning {w.lower()} in detail.",
        )
        for w, t, tier in words
    ]
    lays = grid.build_layouts([c.to_grid_candidate() for c in pool], k=5, seed=42, time_limit_s=3.0)
    dm = model.default_model()
    by_ans = {c.answer: c for c in pool}
    chosen, styles, pred = creator.choose_layout_and_styles(lays, by_ans, dm, seed=42, n_runs=100)
    assert len(styles) == 8
    assert set(styles.values()) <= {"direct", "indirect"}
    assert set(pred) == {"sports_fan", "entertainment_fan", "current_affairs_fan"}

    puzzle = creator.assemble_puzzle(
        puzzle_id="dev-2026-12-27",
        news_date="2026-12-27",
        layout=chosen,
        clues={w.answer: f"Concrete factual news reference for slot {w.id}" for w in chosen.words},
        styles=styles,
        by_answer=by_ans,
    )
    assert check_puzzle(puzzle) == []
    text = creator.format_puzzle_plain_text(puzzle, pred=pred)
    assert "Grid:" in text
    assert "Clues:" in text
    assert "Sources:" in text
