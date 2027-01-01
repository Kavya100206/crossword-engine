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


def test_help_level_1_prompt_bans_stale_keeps_label_and_description() -> None:
    p1 = candidates.build_clue_prompt([(_sample_cand(), "direct")], help_level=1)
    assert "first name" in p1 and "surname" in p1
    assert "now, latest" in p1
    assert "NEVER remove the factual description" in p1


def test_quality_checks_generic_meta_and_name_role() -> None:
    from crossword import news

    art = news.Article(
        article_id="a1",
        title="Kapil Dev and Wasim Akram talk cricket",
        url="https://example.com/a1",
        source="ex",
        published_at_utc="2026-12-28T10:00:00Z",
        published_date="2026-12-28",
        topic="sports",
        text=(
            "Former captain Kapil Dev spoke about commentary. "
            "Pakistan legend Wasim Akram discussed fans across sports this season. "
            "Those are the best trends today."
        ),
        word_count=260,
        provider="rss:ex",
    )
    pool, rej = candidates.verify_proposals(
        [
            {"answer": "SPORTS", "article_id": "a1"},
            {"answer": "SEASON", "article_id": "a1"},
            {"answer": "BEST", "article_id": "a1"},
            {"answer": "TRENDS", "article_id": "a1"},
            {"answer": "DEV", "article_id": "a1"},
            {"answer": "WASIM", "article_id": "a1"},
        ],
        [art],
        news_date="2026-12-28",
        strict_quality=True,
    )
    assert rej["generic_answer"] == 4
    by_ans = {c.answer: c for c in pool}
    assert by_ans["DEV"].name_role == "surname"
    assert by_ans["WASIM"].name_role == "first"

    # Clues mentioning passage, narrator, or mentioned are rejected under strict_quality (help_level>=1 / run-final).
    for word in ("passage", "narrator", "mentioned"):
        errs = candidates.check_clue("CRICKET", f"Term {word} in the match report from Mumbai", strict_quality=True)
        assert any(word in e for e in errs)
        # v1 (strict_quality=False) stays untouched for exact replay.
        assert candidates.check_clue("CRICKET", f"Term {word} in the match report from Mumbai", strict_quality=False) == []

    # First name / surname label checked against the full name in the article under strict_quality.
    dev_bad = candidates.check_clue("DEV", "First name of former captain who spoke about commentary", is_person_name=True, name_role=by_ans["DEV"].name_role, strict_quality=True)
    assert any("surname" in e for e in dev_bad)
    dev_ok = candidates.check_clue("DEV", "Surname of former captain who spoke about commentary", is_person_name=True, name_role=by_ans["DEV"].name_role, strict_quality=True)
    assert dev_ok == []

    wasim_bad = candidates.check_clue("WASIM", "Surname of Pakistan legend who discussed cricket fans", is_person_name=True, name_role=by_ans["WASIM"].name_role, strict_quality=True)
    assert any("first name" in e for e in wasim_bad)
    wasim_ok = candidates.check_clue("WASIM", "First name of Pakistan legend who discussed cricket fans", is_person_name=True, name_role=by_ans["WASIM"].name_role, strict_quality=True)
    assert wasim_ok == []


def test_required_names_and_sheikh_title() -> None:
    from crossword import news

    art = news.Article(
        article_id="n1",
        title="Mamitha Baiju, Nikin Jose, Kamal Haasan, Janhvi Kapoor and Sheikh Hasina",
        url="https://example.com/n1",
        source="ex",
        published_at_utc="2026-12-28T10:00:00Z",
        published_date="2026-12-28",
        topic="entertainment",
        text=(
            "Actress Mamitha Baiju praised the film. "
            "Batter Nikin Jose hit a century. "
            "Veteran Kamal Haasan recalled an early shoot. "
            "Star Janhvi Kapoor attended the dinner. "
            "Former leader Sheikh Hasina arrived at the border."
        ),
        word_count=260,
        provider="rss:ex",
    )
    pool, rej = candidates.verify_proposals(
        [
            {"answer": "BAIJU", "article_id": "n1"},
            {"answer": "JOSE", "article_id": "n1"},
            {"answer": "HAASAN", "article_id": "n1"},
            {"answer": "JANHVI", "article_id": "n1"},
            {"answer": "SHEIKH", "article_id": "n1"},
        ],
        [art],
        news_date="2026-12-28",
        strict_quality=True,
    )
    assert rej["title_word"] == 1
    by_ans = {c.answer: c for c in pool}
    assert set(by_ans) == {"BAIJU", "JOSE", "HAASAN", "JANHVI"}
    assert by_ans["BAIJU"].name_role == "surname"
    assert by_ans["JOSE"].name_role == "surname"
    assert by_ans["HAASAN"].name_role == "surname"
    assert by_ans["JANHVI"].name_role == "first"

    # Also verify run-final supports --use-v1 and --state-dir CLI flags.
    from crossword import cli
    p = cli.build_parser()
    args_def = p.parse_args(["run-final"])
    assert args_def.use_v1 is False and args_def.state_dir is None
    args_v1 = p.parse_args(["run-final", "--use-v1"])
    assert args_v1.use_v1 is True


def test_run_dev_v2_cli_exits_without_yes_and_run_final_defaults_to_v2(capsys) -> None:
    import inspect
    from crossword import cli, loop

    code = cli.main(["run-dev-v2"])
    out = capsys.readouterr().out
    assert code == 2
    assert "run-dev-v2" in out
    assert "--yes" in out

    sig = inspect.signature(loop.run_final)
    assert sig.parameters["state_dir"].default == Path("creator_state/v2/round_5")


def test_fresh_flag_never_skips_completed_rounds(tmp_path: Path, monkeypatch) -> None:
    import json
    from crossword import config, loop, news
    from tests.test_loop import _make_fake_day

    cfg = config.load_config()
    day = "2026-12-25"
    _make_fake_day(tmp_path, day)
    st = tmp_path / "state"
    model.default_model().save(st)
    seen_calls = 0

    monkeypatch.setattr(loop, "verify_frozen_player", lambda c: "test-fp")
    monkeypatch.setattr(
        candidates,
        "generate_clues",
        lambda reqs, client, model, batch_size=6, pace=True, help_level=0: {
            c.answer: f"Factual news description for entry number {i + 1}" for i, (c, _) in enumerate(reqs)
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
        nonlocal seen_calls
        seen_calls += 1
        return {
            "play": {"persona": persona, "attempts": [], "gave_up": False, "words_solved": 0},
            "trace": [],
            "calls_used": 1,
            "live_calls": 1,
            "tokens": 100,
        }

    monkeypatch.setattr(loop.player, "play_puzzle", fake_play)

    code1, _ = loop.run_suite(
        cfg=cfg, days=[day], state_dir=st, out_dir=tmp_path / "out",
        log_json_path=tmp_path / "log.json", log_md_path=tmp_path / "log.md",
        title="Fresh test", pools_dir=tmp_path / "pools", articles_dir=tmp_path / "articles",
        seen_days_path=tmp_path / "seen.json", fresh=False,
    )
    assert code1 == 0 and seen_calls == 3

    # Without --fresh: skips completed round (still 3).
    code2, _ = loop.run_suite(
        cfg=cfg, days=[day], state_dir=st, out_dir=tmp_path / "out",
        log_json_path=tmp_path / "log.json", log_md_path=tmp_path / "log.md",
        title="Fresh test", pools_dir=tmp_path / "pools", articles_dir=tmp_path / "articles",
        seen_days_path=tmp_path / "seen.json", fresh=False,
    )
    assert code2 == 0 and seen_calls == 3

    # With --fresh: NEVER skips (reruns -> 6).
    code3, _ = loop.run_suite(
        cfg=cfg, days=[day], state_dir=st, out_dir=tmp_path / "out",
        log_json_path=tmp_path / "log.json", log_md_path=tmp_path / "log.md",
        title="Fresh test", pools_dir=tmp_path / "pools", articles_dir=tmp_path / "articles",
        seen_days_path=tmp_path / "seen.json", fresh=True,
    )
    assert code3 == 0 and seen_calls == 6
