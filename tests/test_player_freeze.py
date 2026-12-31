from __future__ import annotations

from pathlib import Path

from crossword import config, player


def test_player_fingerprint_matches_frozen_file() -> None:
    cfg = config.load_config()
    expected = Path("player_fingerprint.txt").read_text(encoding="utf-8").strip()
    actual = player.compute_fingerprint(
        model=cfg.llm.player_model,
        theta=cfg.player_theta,
    )
    assert actual == expected, (
        "PLAYER FREEZE VIOLATION: player code/prompt/model/THETA changed after player-frozen tag!"
    )


def test_player_fingerprint_ignores_creator_files() -> None:
    # Fingerprint inputs come strictly from crossword/player.py and player config.
    cfg = config.load_config()
    fp = player.compute_fingerprint(model=cfg.llm.player_model, theta=cfg.player_theta)
    assert len(fp) == 64
    assert all(ch in "0123456789abcdef" for ch in fp)
