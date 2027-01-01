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


def _make_complete_snapshot(tmp_path: Path, day: str) -> None:
    """Create a complete snapshot passing >=40 usable articles and >=5 after 18:00 IST."""
    words = [
        ("WICKET", "sports"), ("MEDAL", "sports"), ("STRIKER", "sports"), ("CAPTAIN", "sports"),
        ("ALBUM", "entertainment"), ("ACTOR", "entertainment"), ("SINGER", "entertainment"), ("CINEMA", "entertainment"),
        ("BUDGET", "current_affairs"), ("MERGER", "current_affairs"), ("TARIFF", "current_affairs"), ("SENATE", "current_affairs"),
    ]
    arts = []
    pool = []
    for i in range(42):
        w, t = words[i % len(words)]
        aid = f"{day}-a{i}"
        url = f"https://example.com/{day}/art{i}"
        ts = f"{day}T13:30:00Z" if i < 6 else f"{day}T04:30:00Z"  # 19:00 IST vs 10:00 IST
        arts.append(
            news.Article(
                article_id=aid,
                title=f"Distinct alpha{i} beta{i} gamma{i} delta{i}",
                url=url,
                source="ex",
                published_at_utc=ts,
                published_date=day,
                topic=t,
                text=f"Detailed body report covering {w.lower()} clearly number {i}. " * 20,
                word_count=260,
                provider="rss:ex",
            ).to_dict()
        )
        if i < len(words):
            pool.append(
                candidates.WordCandidate(
                    answer=w,
                    topic=t,
                    article_id=aid,
                    source_title=f"Distinct alpha{i} beta{i} gamma{i} delta{i}",
                    source_url=url,
                    published_date=day,
                    tier="H",
                    article_len=260,
                    freq_in_day=1,
                    passage=f"Detailed body report covering {w.lower()} clearly number {i}.",
                ).to_dict()
            )
    (tmp_path / "snapshots").mkdir(parents=True, exist_ok=True)
    (tmp_path / "pools").mkdir(parents=True, exist_ok=True)
    (tmp_path / "snapshots" / f"{day}.json").write_text(json.dumps(arts), encoding="utf-8")
    (tmp_path / "pools" / f"{day}.json").write_text(json.dumps(pool), encoding="utf-8")


def test_run_final_cli_exits_without_yes(capsys) -> None:
    from crossword import cli

    code = cli.main(["run-final"])
    out = capsys.readouterr().out
    assert code == 2
    assert "run-final" in out
    assert "--yes" in out


def test_run_final_refuses_seen_or_incomplete_before_any_llm_call(tmp_path: Path, monkeypatch) -> None:
    from datetime import datetime, timedelta, timezone
    import pytest

    IST = timezone(timedelta(hours=5, minutes=30))
    cfg = config.load_config()
    days = ["2026-12-31", "2027-01-01", "2027-01-02"]
    for d in days:
        _make_complete_snapshot(tmp_path, d)
    seen_path = tmp_path / "seen_days.json"
    calls = 0
    monkeypatch.setattr(loop, "verify_frozen_player", lambda c: "frozen-test-fp")
    monkeypatch.setattr(
        candidates,
        "generate_clues",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("LLM must NOT be called!")),
    )

    # 1. Incomplete day (too early) refused before any LLM call.
    with pytest.raises(ValueError, match="not ended"):
        loop.run_final(
            cfg=cfg,
            days=days,
            state_dir=Path("creator_state/round_5"),
            out_dir=tmp_path / "submission",
            log_json_path=tmp_path / "final.json",
            log_md_path=tmp_path / "final.md",
            pools_dir=tmp_path / "pools",
            snapshots_dir=tmp_path / "snapshots",
            articles_dir=tmp_path / "articles",
            seen_days_path=seen_path,
            now_ist=datetime(2027, 1, 3, 0, 10, 0, tzinfo=IST),
        )
    assert calls == 0

    # 2. Already-seen day refused before any LLM call.
    news.mark_day_seen("2026-12-31", reason="dev", path=seen_path)
    with pytest.raises(ValueError, match="already in seen_days"):
        loop.run_final(
            cfg=cfg,
            days=days,
            state_dir=Path("creator_state/round_5"),
            out_dir=tmp_path / "submission",
            log_json_path=tmp_path / "final.json",
            log_md_path=tmp_path / "final.md",
            pools_dir=tmp_path / "pools",
            snapshots_dir=tmp_path / "snapshots",
            articles_dir=tmp_path / "articles",
            seen_days_path=seen_path,
            now_ist=datetime(2027, 1, 3, 1, 0, 0, tzinfo=IST),
        )


def test_run_final_marks_seen_after_pass_and_rerun_skips_finished(tmp_path: Path, monkeypatch) -> None:
    from datetime import datetime, timedelta, timezone

    IST = timezone(timedelta(hours=5, minutes=30))
    cfg = config.load_config()
    days = ["2026-12-31", "2027-01-01", "2027-01-02"]
    for d in days:
        _make_complete_snapshot(tmp_path, d)
    seen_path = tmp_path / "seen_days.json"
    out_dir = tmp_path / "submission"
    player_calls = 0

    monkeypatch.setattr(loop, "verify_frozen_player", lambda c: "frozen-test-fp")
    monkeypatch.setattr(
        candidates,
        "generate_clues",
        lambda reqs, client, model, batch_size=6, pace=True: {
            c.answer: f"Concrete factual news clue for slot number {i + 1}" for i, (c, _) in enumerate(reqs)
        },
    )
    monkeypatch.setattr(
        candidates,
        "judge_clues",
        lambda items, client, model, pace=True: {
            c.answer: candidates.JudgeResult(c.answer, True, True, "ok", c.passage, True) for c, _ in items
        },
    )

    def fake_play(puzzle_pub, persona, corpus, client, model, answer_checker, theta=0.5):
        nonlocal player_calls
        player_calls += 1
        return {
            "play": {"persona": persona, "attempts": [], "gave_up": False, "words_solved": 0},
            "trace": [],
            "calls_used": 1,
            "live_calls": 1,
            "tokens": 100,
        }

    monkeypatch.setattr(loop.player, "play_puzzle", fake_play)
    ready = datetime(2027, 1, 3, 1, 0, 0, tzinfo=IST)

    code1, e1 = loop.run_final(
        cfg=cfg,
        days=days,
        state_dir=Path("creator_state/round_5"),
        out_dir=out_dir,
        log_json_path=tmp_path / "final.json",
        log_md_path=tmp_path / "final.md",
        pools_dir=tmp_path / "pools",
        snapshots_dir=tmp_path / "snapshots",
        articles_dir=tmp_path / "articles",
        seen_days_path=seen_path,
        now_ist=ready,
    )
    assert code1 == 0
    assert len(e1) == 3
    assert player_calls == 9  # 3 days x 3 personas
    for idx, d in enumerate(days, start=1):
        p = json.loads((out_dir / f"final-{idx}.json").read_text(encoding="utf-8"))
        assert p["puzzle_id"] == f"final-{idx}"
        assert p["news_date"] == d
        assert check_puzzle(p) == []
        assert news.is_day_seen(d, path=seen_path) is True

    # Rerun skips all 3 finished valid puzzles (0 player calls!) even though all 3 days are now seen.
    code2, e2 = loop.run_final(
        cfg=cfg,
        days=days,
        state_dir=Path("creator_state/round_5"),
        out_dir=out_dir,
        log_json_path=tmp_path / "final.json",
        log_md_path=tmp_path / "final.md",
        pools_dir=tmp_path / "pools",
        snapshots_dir=tmp_path / "snapshots",
        articles_dir=tmp_path / "articles",
        seen_days_path=seen_path,
        now_ist=ready,
    )
    assert code2 == 0
    assert len(e2) == 3
    assert player_calls == 9  # ZERO additional calls!
