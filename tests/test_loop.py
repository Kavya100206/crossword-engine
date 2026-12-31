from __future__ import annotations

import json
from pathlib import Path

from crossword import candidates, config, llm, loop, model, news
from starter.check_puzzle import check as check_puzzle


def _make_fake_day(tmp_path: Path, day: str) -> None:
    words = [
        ("WICKET", "sports"),
        ("MEDAL", "sports"),
        ("STRIKER", "sports"),
        ("CAPTAIN", "sports"),
        ("ALBUM", "entertainment"),
        ("ACTOR", "entertainment"),
        ("SINGER", "entertainment"),
        ("CINEMA", "entertainment"),
        ("BUDGET", "current_affairs"),
        ("MERGER", "current_affairs"),
        ("TARIFF", "current_affairs"),
        ("SENATE", "current_affairs"),
    ]
    arts = []
    pool = []
    for w, t in words:
        aid = f"{day}-{w}"
        url = f"https://example.com/{day}/{w.lower()}"
        arts.append(
            news.Article(
                article_id=aid,
                title=f"Story about {w.lower()}",
                url=url,
                source="ex",
                published_at_utc=f"{day}T10:00:00Z",
                published_date=day,
                topic=t,
                text=f"Detailed body report covering {w.lower()} clearly. " * 20,
                word_count=260,
                provider="rss:ex",
            ).to_dict()
        )
        pool.append(
            candidates.WordCandidate(
                answer=w,
                topic=t,
                article_id=aid,
                source_title=f"Story about {w.lower()}",
                source_url=url,
                published_date=day,
                tier="H",
                article_len=260,
                freq_in_day=1,
                passage=f"Detailed body report covering {w.lower()} clearly.",
            ).to_dict()
        )
    (tmp_path / "articles").mkdir(parents=True, exist_ok=True)
    (tmp_path / "pools").mkdir(parents=True, exist_ok=True)
    (tmp_path / "articles" / f"{day}.json").write_text(json.dumps(arts), encoding="utf-8")
    (tmp_path / "pools" / f"{day}.json").write_text(json.dumps(pool), encoding="utf-8")


def test_loop_pauses_on_rate_limit_and_resumes_from_cache(tmp_path: Path, monkeypatch) -> None:
    cfg = config.load_config()
    day1, day2 = "2026-12-25", "2026-12-26"
    _make_fake_day(tmp_path, day1)
    _make_fake_day(tmp_path, day2)
    state_dir = tmp_path / "state"
    model.default_model().save(state_dir)

    should_rate_limit = True
    player_calls = 0

    def fake_clue_fn(reqs, client, model, batch_size=6, pace=True):
        return {c.answer: f"Factual news description for entry number {i + 1}" for i, (c, _) in enumerate(reqs)}

    def fake_judge_fn(items, client, model, pace=True):
        return {
            c.answer: candidates.JudgeResult(c.answer, True, True, "ok", c.passage, True)
            for c, _ in items
        }

    def fake_play(puzzle_pub, persona, corpus, client, model, answer_checker, theta=0.5):
        nonlocal should_rate_limit, player_calls
        player_calls += 1
        if should_rate_limit and puzzle_pub["news_date"] == day2:
            raise llm.RateLimitPauseError(model, retry_after_s=3600.0, message="429 rolling limit")
        return {
            "play": {"persona": persona, "attempts": [], "gave_up": False, "words_solved": 0},
            "trace": [],
            "calls_used": 1,
            "live_calls": 1,
            "tokens": 100,
        }

    monkeypatch.setattr(candidates, "generate_clues", fake_clue_fn)
    monkeypatch.setattr(candidates, "judge_clues", fake_judge_fn)
    monkeypatch.setattr(loop.player, "play_puzzle", fake_play)
    monkeypatch.setattr(loop, "verify_frozen_player", lambda cfg: "test-frozen-fp")

    # First run completes day1, pauses cleanly (exit 3) on day2 rate limit.
    code1, entries1 = loop.run_suite(
        cfg=cfg,
        days=[day1, day2],
        state_dir=state_dir,
        out_dir=tmp_path / "out",
        log_json_path=tmp_path / "log.json",
        log_md_path=tmp_path / "log.md",
        title="Test",
        pools_dir=tmp_path / "pools",
        articles_dir=tmp_path / "articles",
        seen_days_path=tmp_path / "seen.json",
        wait_on_limit_max_s=0.0,
    )
    assert code1 == 3
    assert len(entries1) == 1
    assert (tmp_path / "out" / "round_1.json").exists()
    assert not check_puzzle(json.loads((tmp_path / "out" / "round_1.json").read_text()))

    # Re-running the EXACT same command skips day1 and completes day2!
    should_rate_limit = False
    calls_before_resume = player_calls
    code2, entries2 = loop.run_suite(
        cfg=cfg,
        days=[day1, day2],
        state_dir=state_dir,
        out_dir=tmp_path / "out",
        log_json_path=tmp_path / "log.json",
        log_md_path=tmp_path / "log.md",
        title="Test",
        pools_dir=tmp_path / "pools",
        articles_dir=tmp_path / "articles",
        seen_days_path=tmp_path / "seen.json",
        wait_on_limit_max_s=0.0,
    )
    assert code2 == 0
    assert len(entries2) == 2
    assert player_calls - calls_before_resume == 3  # ONLY day2 played!
    assert (tmp_path / "log.md").exists()
