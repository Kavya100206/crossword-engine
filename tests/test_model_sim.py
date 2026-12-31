from __future__ import annotations

import json
from pathlib import Path

from crossword import cli, model


def test_censoring_skips_unattempted_words_and_updates_attempted_only(tmp_path: Path) -> None:
    dm = model.default_model(version=0)
    puzzle = {
        "puzzle_id": "test-1",
        "news_date": "2026-12-27",
        "words": [
            {"id": "1A", "answer": "ONE", "topic": "sports"},
            {"id": "2A", "answer": "TWO", "topic": "sports"},
            {"id": "3A", "answer": "THREE", "topic": "sports"},
            {"id": "4A", "answer": "FOUR", "topic": "entertainment"},
        ],
        "plays": [
            {
                "persona": "sports_fan",
                "attempts": [
                    {"word": "1A", "guess": "ONE"},     # hit -> own|H|direct
                    {"word": "2A", "guess": "WRONG"},   # miss -> own|H|direct
                    {"word": "3A", "guess": ""},        # miss -> own|B|indirect
                    # 4A NOT attempted (censored after give-up!)
                ],
                "gave_up": True,
                "words_solved": 1,
            },
            {"persona": "entertainment_fan", "attempts": [], "gave_up": False, "words_solved": 0},
            {"persona": "current_affairs_fan", "attempts": [], "gave_up": False, "words_solved": 0},
        ],
    }
    meta = {
        "ONE": ("H", "direct"),
        "TWO": ("H", "direct"),
        "THREE": ("B", "indirect"),
        "FOUR": ("H", "direct"),
    }
    pred = {"sports_fan": 2.5, "entertainment_fan": 2.5, "current_affairs_fan": 2.5}
    updated, report = model.update_from_round(dm, puzzle, meta, pred=pred)

    # Round-0 dm must remain untouched (pure copy update).
    assert dm.version == 0
    assert dm.cells["own|H|direct"].alpha == 3.4
    assert updated.version == 1

    # own|H|direct got 1 hit + 1 miss -> alpha +1, beta +1, obs=2.
    c_hd = updated.cells["own|H|direct"]
    assert abs(c_hd.alpha - 4.4) < 1e-9
    assert abs(c_hd.beta - 1.6) < 1e-9
    assert updated.obs_counts["own|H|direct"] == 2

    # own|B|indirect got 1 miss (empty guess counts as miss!) -> beta +1, obs=1.
    c_bi = updated.cells["own|B|indirect"]
    assert abs(c_bi.beta - 3.0) < 1e-9
    assert updated.obs_counts["own|B|indirect"] == 1

    # 4A (other|H|direct for sports_fan) was censored -> ZERO update!
    assert updated.obs_counts["other|H|direct"] == 0
    # 1 censored for sports_fan (4A) + 4 each for the two dummy empty personas = 9.
    assert report["censored_count"] == 9
    sports_censored = [o["word_id"] for o in report["observations"] if o["persona"] == "sports_fan" and not o["attempted"]]
    assert sports_censored == ["4A"]
    assert abs(report["calibration_error"]["sports_fan"] - (1 - 2.5)) < 1e-9
    assert "own|H|direct" in report["plain_summary"]

    # State save/load round-trip preserves version and obs_counts.
    updated.save(tmp_path / "round_1")
    loaded = model.DifficultyModel.load(tmp_path / "round_1")
    assert loaded.version == 1
    assert loaded.obs_counts["own|H|direct"] == 2
    assert loaded.obs_counts["other|H|direct"] == 0


def test_200_seed_simulated_player_benchmark_structure() -> None:
    res = model.run_simulated_benchmark(n_seeds=40, n_rounds=5)
    assert res["n_seeds"] == 40
    assert res["n_rounds"] == 5
    assert 0.0 <= res["learning"]["all_in_band_r5_rate"] <= 1.0
    assert 0.0 <= res["frozen"]["all_in_band_r5_rate"] <= 1.0
    assert len(res["mean_obs_per_cell"]) == 8
    # Realistic H/direct-heavy pool leaves some sparse cells.
    assert res["mean_obs_per_cell"]["own|H|direct"] > res["mean_obs_per_cell"]["other|B|indirect"]


def test_compare_heldout_cli_exits_without_yes(capsys) -> None:
    code = cli.main(["compare-heldout"])
    out = capsys.readouterr().out
    assert code == 2
    assert "2026-12-30" in out
    assert "--yes" in out


def test_predict_layout_deterministic_across_hash_seeds() -> None:
    import os, subprocess, sys

    code = (
        "import json; from crossword import model; "
        "dm = model.default_model(); "
        "words = [('sports','H','direct')]*4 + [('entertainment','B','indirect')]*4; "
        "print(json.dumps(model.predict_layout(words, dm, seed=42, n_runs=100), sort_keys=True))"
    )
    out1 = subprocess.check_output([sys.executable, "-c", code], env={**os.environ, "PYTHONHASHSEED": "1"}, text=True)
    out2 = subprocess.check_output([sys.executable, "-c", code], env={**os.environ, "PYTHONHASHSEED": "2"}, text=True)
    assert out1 == out2
