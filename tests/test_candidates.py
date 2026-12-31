from __future__ import annotations

import pytest

from crossword import candidates, grid, news


def _art(
    aid: str,
    title: str,
    text: str,
    topic: str = "sports",
    published_date: str = "2026-12-27",
    url: str = "https://example.com/a",
) -> news.Article:
    return news.Article(
        article_id=aid,
        title=title,
        url=url,
        source="ex",
        published_at_utc=f"{published_date}T10:00:00Z",
        published_date=published_date,
        topic=topic,
        text=text,
        word_count=len(text.split()),
        provider="rss:ex",
    )


def test_normalize_answer_strips_accents_and_case() -> None:
    assert candidates.normalize_answer("café") == "CAFE"
    assert candidates.normalize_answer("  wicket  ") == "WICKET"
    assert candidates.normalize_answer("re-run") == "RERUN"


def test_verify_candidates_counts_all_rejection_reasons() -> None:
    a1 = _art(
        "a1",
        "Thriller wicket seals final win",
        "The dramatic final wicket fell on the last ball. Café fans celebrated across the stadium. "
        "Note that smart is only a partial match here. The team wins today.",
        topic="sports",
    )
    a2 = _art(
        "a2",
        "Old article",
        "This mentions a wicket and a trophy on another day.",
        topic="sports",
        published_date="2026-12-26",
        url="https://example.com/a2",
    )
    a3 = _art(
        "a3",
        "Bad url article",
        "This mentions a bowler in the test match.",
        topic="sports",
        url="ftp://bad.example/a3",
    )
    raw = [
        {"answer": "wicket", "article_id": "a1"},      # keep (tier H)
        {"answer": "WICKET", "article_id": "a1"},      # duplicate
        {"answer": "café", "article_id": "a1"},        # keep (accent stripped, tier B)
        {"answer": "at", "article_id": "a1"},          # too short / bad format
        {"answer": "SUPERLONGWORD", "article_id": "a1"},  # too long
        {"answer": "ART", "article_id": "a1"},         # substring of smart only, not whole word
        {"answer": "THE", "article_id": "a1"},         # stopword
        {"answer": "missing", "article_id": "a1"},     # not in text
        {"answer": "trophy", "article_id": "a2"},      # wrong date
        {"answer": "bowler", "article_id": "a3"},      # bad url
        {"answer": "ghost", "article_id": "unknown"},  # unknown article
    ]
    pool, rejections = candidates.verify_proposals(raw, [a1, a2, a3], news_date="2026-12-27")
    answers = {c.answer: c for c in pool}
    assert set(answers) == {"WICKET", "CAFE"}
    assert answers["WICKET"].tier == "H"
    assert answers["CAFE"].tier == "B"
    assert rejections["duplicate"] == 1
    assert rejections["bad_format"] == 2
    assert rejections["not_in_article"] == 2  # ART (substring only) and missing
    assert rejections["stopword"] == 1
    assert rejections["wrong_date"] == 1
    assert rejections["bad_url"] == 1
    assert rejections["unknown_article"] == 1


def test_tier_h_checks_all_headlines_that_day() -> None:
    a1 = _art("a1", "Match summary from Mumbai", "The stadium packed tightly for the derby.", url="https://ex.com/1")
    a2 = _art("a2", "City derby draws record crowd", "Unrelated text here.", url="https://ex.com/2")
    pool, _ = candidates.verify_proposals([{"answer": "DERBY", "article_id": "a1"}], [a1, a2], "2026-12-27")
    assert len(pool) == 1
    assert pool[0].tier == "H"
    assert pool[0].freq_in_day == 2


def test_extract_passage_centers_on_answer_and_caps_words() -> None:
    before = " ".join(f"pre{i}" for i in range(150))
    after = " ".join(f"post{i}" for i in range(150))
    text = f"{before}. The bowler claimed a crucial wicket late on. {after}."
    passage = candidates.extract_passage(text, "WICKET", window_words=60)
    assert "wicket" in passage.lower()
    assert len(passage.split()) <= 70


def test_clue_checks_reject_hidden_substring_length_and_stale() -> None:
    # Hidden substring inside "Start" must be rejected (exact checker rule!).
    errs = candidates.check_clue("ART", "Start of the winter cricket season")
    assert any("contains the answer" in e for e in errs)

    # Too short / too long
    assert any("length" in e for e in candidates.check_clue("WICKET", "Final ball"))
    assert any("length" in e for e in candidates.check_clue("WICKET", "x " * 70))

    # Stale wording rejected unless dated
    stale = candidates.check_clue("WICKET", "Latest dismissal that sealed a thrilling victory")
    assert any("stale" in e for e in stale)
    dated = candidates.check_clue("WICKET", "Latest dismissal on Dec 27 that sealed a win")
    assert dated == []

    # Clean clue passes
    assert candidates.check_clue("WICKET", "It fell on the last ball to seal a one-run win") == []


def test_headline_only_answer_dropped_and_body_passage_centered() -> None:
    headline_only = _art(
        "h1",
        "Captain Shreyas Iyer rediscovers touch",
        "Dasun Shanaka smashed a no-look flick for four off Siraj before India won by 17 runs.",
    )
    pool, rej = candidates.verify_proposals(
        [{"answer": "SHREYAS", "article_id": "h1"}],
        [headline_only],
        news_date="2026-12-27",
    )
    assert pool == []
    assert rej["headline_only"] == 1

    # When SHREYAS appears later in the body, passage must center on that body sentence, NOT headline/Shanaka intro.
    intro = " ".join(f"shanaka{i}" for i in range(130))
    body = f"{intro}. Late on, Shreyas guided the chase calmly with a half-century. " + " ".join(
        f"end{i}" for i in range(130)
    )
    with_body = _art("h2", "Captain Shreyas Iyer rediscovers touch", body)
    pool2, _ = candidates.verify_proposals(
        [{"answer": "SHREYAS", "article_id": "h2"}],
        [with_body],
        news_date="2026-12-27",
        passage_words=60,
    )
    assert len(pool2) == 1
    assert "shreyas guided the chase calmly" in pool2[0].passage.lower()
    assert not pool2[0].passage.startswith("Captain Shreyas Iyer")


def test_clue_checks_allow_plain_name_label_and_normalize_ascii() -> None:
    assert candidates.normalize_clue_ascii("Captain\u2019s Rs\u202f343\u2011crore win") == "Captain's Rs 343-crore win"
    assert candidates.check_clue("SHAH", "Bollywood actor's first name in King box office report") == []
    assert candidates.check_clue("KOHLI", "Cricketer's surname after fans mobbed his car in Mysuru") == []


def test_katra_extra_unsupported_detail_case() -> None:
    passage = (
        '"To clear the heavy rush, seven special trains were arranged, including two '
        'Srinagar-Katra specials on December 26 and five Srinagar-Katra specials on '
        'December 27," a senior Railway official said.'
    )
    clue = "special trains ran from Srinagar to the pilgrimage town at the valley's southern end"
    assert "southern end" not in passage.lower()
    res = candidates.validate_judge_response(
        [
            {
                "answer": "KATRA",
                "supported": False,
                "unique": True,
                "evidence": passage,
                "reason": "Passage does not state Katra is at the valley's southern end or a pilgrimage town.",
            }
        ],
        expected_answers=["KATRA"],
        passages={"KATRA": passage},
    )
    assert res["KATRA"].passed is False
    assert res["KATRA"].supported is False


def test_judge_omitted_word_fails_closed_is_logged_and_rebuilt(tmp_path: Path, capsys) -> None:
    import json
    from crossword import llm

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
        ("VERITY", "sports"),
    ]
    pool = [
        candidates.WordCandidate(
            answer=w,
            topic=t,
            article_id=f"a-{w}",
            source_title=f"Sample title {w}",
            source_url=f"https://example.com/{w.lower()}",
            published_date="2026-12-25",
            tier="H",
            article_len=300,
            freq_in_day=1,
            passage=f"Clear sentence mentioning {w.lower()} directly.",
        )
        for w, t in words
    ]

    # Always omit VERITY in both initial judge call and repair retry.
    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        prompt = payload["messages"][0]["content"]
        items = []
        for c in pool:
            if c.answer == "VERITY":
                continue
            if f"answer: {c.answer}\n" in prompt:
                items.append(
                    {
                        "answer": c.answer,
                        "supported": True,
                        "unique": True,
                        "evidence": c.passage,
                        "reason": "Direct match.",
                    }
                )
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": json.dumps({"results": items})}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            },
        )

    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key="test", post_fn=fake_post)
    result = candidates.build_verified_puzzle_layout(
        pool=pool,
        choose_layout_fn=lambda lays: (lays[0], {w.answer: "direct" for w in lays[0].words}),
        clue_fn=lambda reqs: {c.answer: f"Concrete factual news clue for slot {i + 1}" for i, (c, _) in enumerate(reqs)},
        judge_fn=lambda items: candidates.judge_clues(items, client=client, model="openai/gpt-oss-120b", pace=False),
        seed=42,
        max_loops=3,
    )
    out = capsys.readouterr().out
    assert all(w.answer != "VERITY" for w in result.layout.words)
    assert all(result.judge_results[w.answer].passed for w in result.layout.words)
    if "VERITY" in result.banned:
        assert "JUDGE_OMITTED_FAIL_CLOSED: VERITY" in out
    else:
        # Also test judge_clues directly when VERITY is in the batch.
        direct = candidates.judge_clues(
            [(pool[-1], "Concrete clue mentioning nothing special"), (pool[0], "Concrete clue for wicket")],
            client=client,
            model="openai/gpt-oss-120b",
            pace=False,
        )
        assert direct["VERITY"].passed is False
        assert direct["VERITY"].evidence_ok is False
        assert "omitted" in direct["VERITY"].reason.lower()
        assert "JUDGE_OMITTED_FAIL_CLOSED: VERITY" in capsys.readouterr().out


def test_creator_five_hard_rules() -> None:
    # 1. Cross-clue leak: clue for VIRAT must NOT contain another grid answer KOHLI.
    errs = candidates.check_clue(
        "VIRAT",
        "Kohli declined official security after fans swarmed his car",
        forbidden_answers=["VIRAT", "KOHLI", "SHAH"],
    )
    assert any("KOHLI" in e for e in errs)

    # 2. Person-name detection & shared conflict keys (VIRAT and KOHLI share person:KOHLI_VIRAT).
    art_vk = _art(
        "vk1",
        "Virat Kohli declines security",
        "Cricketer Virat Kohli declined police security in Mysuru. Virat Kohli later returned home.",
        url="https://example.com/vk",
    )
    # 3. Multi-word place fragment SRI from Sri Lanka must be dropped.
    art_sri = _art(
        "sl1",
        "India vs Sri Lanka",
        "India face Sri Lanka in Pune in the third match.",
        url="https://example.com/sl",
    )
    pool, rej = candidates.verify_proposals(
        [
            {"answer": "VIRAT", "article_id": "vk1"},
            {"answer": "KOHLI", "article_id": "vk1"},
            {"answer": "SRI", "article_id": "sl1"},
        ],
        [art_vk, art_sri],
        news_date="2026-12-27",
    )
    assert rej["name_fragment"] == 1
    by_ans = {c.answer: c for c in pool}
    assert set(by_ans) == {"VIRAT", "KOHLI"}
    assert by_ans["VIRAT"].is_person_name is True
    assert by_ans["KOHLI"].is_person_name is True
    assert set(by_ans["VIRAT"].name_keys) & set(by_ans["KOHLI"].name_keys)

    # 4. Person-name clue MUST plainly include 'first name' or 'surname'.
    assert any("first name" in e for e in candidates.check_clue("KOHLI", "Cricketer who declined security in Mysuru", is_person_name=True))
    assert candidates.check_clue("KOHLI", "Cricketer's surname after fans mobbed his car", is_person_name=True) == []
    assert candidates.check_clue("VIRAT", "Cricketer's first name after fans mobbed his car", is_person_name=True) == []

    # 5. Same source URL produces shared conflict key preventing co-placement in grid.
    vk_grid = [by_ans["VIRAT"].to_grid_candidate(), by_ans["KOHLI"].to_grid_candidate()]
    assert set(vk_grid[0].conflict_keys) & set(vk_grid[1].conflict_keys)


def test_judge_evidence_gate_catches_shreyas_false_positive() -> None:
    passage = (
        "Dasun Shanaka announced himself with a no-look flick for four off Siraj. "
        "Later, Captain Shreyas Iyer steered India through the middle overs calmly."
    )
    # 1. Evidence is verbatim in passage, but credits Shanaka and does NOT contain SHREYAS -> REJECT!
    bad_ev = candidates.validate_judge_response(
        [
            {
                "answer": "SHREYAS",
                "supported": True,
                "unique": True,
                "evidence": "Dasun Shanaka announced himself with a no-look flick for four off Siraj.",
                "reason": "Claims flick matches.",
            }
        ],
        expected_answers=["SHREYAS"],
        passages={"SHREYAS": passage},
    )
    assert bad_ev["SHREYAS"].passed is False
    assert bad_ev["SHREYAS"].evidence_ok is False
    assert "answer" in bad_ev["SHREYAS"].reason.lower()

    # 2. Fabricated evidence not in passage -> REJECT!
    fake_ev = candidates.validate_judge_response(
        [
            {
                "answer": "SHREYAS",
                "supported": True,
                "unique": True,
                "evidence": "Shreyas played a no-look flick in the final over.",
                "reason": "Hallucinated sentence.",
            }
        ],
        expected_answers=["SHREYAS"],
        passages={"SHREYAS": passage},
    )
    assert fake_ev["SHREYAS"].passed is False
    assert fake_ev["SHREYAS"].evidence_ok is False
    assert "verbatim" in fake_ev["SHREYAS"].reason.lower()

    # 3. Verbatim evidence containing SHREYAS -> PASS!
    good_ev = candidates.validate_judge_response(
        [
            {
                "answer": "SHREYAS",
                "supported": True,
                "unique": True,
                "evidence": "Later, Captain Shreyas Iyer steered India through the middle overs calmly.",
                "reason": "Direct match.",
            }
        ],
        expected_answers=["SHREYAS"],
        passages={"SHREYAS": passage},
    )
    assert good_ev["SHREYAS"].passed is True
    assert good_ev["SHREYAS"].evidence_ok is True


def test_judge_validator_requires_schema() -> None:
    valid = [
        {"answer": "WICKET", "supported": True, "unique": True, "evidence": "The wicket fell.", "reason": "Clear match"},
        {"answer": "ALBUM", "supported": False, "unique": True, "evidence": "", "reason": "Wrong count"},
    ]
    parsed = candidates.validate_judge_response(valid, expected_answers=["WICKET", "ALBUM"])
    assert len(parsed) == 2
    assert parsed["ALBUM"].passed is False

    with pytest.raises(ValueError, match="missing"):
        candidates.validate_judge_response([valid[0]], expected_answers=["WICKET", "ALBUM"])


def test_rebuild_loop_never_ships_rejected_word() -> None:
    # Build a small pool where BADWORD is always rejected by judge.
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
        ("BADWORD", "sports"),
    ]
    pool = [
        candidates.WordCandidate(
            answer=w,
            topic=t,
            article_id=f"a-{w}",
            source_title=f"Sample title {w}",
            source_url=f"https://example.com/{w.lower()}",
            published_date="2026-12-27",
            tier="H",
            article_len=300,
            freq_in_day=1,
            passage=f"Concrete passage mentioning {w.lower()} clearly.",
        )
        for w, t in words
    ]

    def fake_clue_fn(reqs: list[tuple[candidates.WordCandidate, str]]) -> dict[str, str]:
        return {c.answer: f"Factual news description for the {style} entry" for c, style in reqs}

    def fake_judge_fn(items: list[tuple[candidates.WordCandidate, str]]) -> dict[str, candidates.JudgeResult]:
        return {
            c.answer: candidates.JudgeResult(
                answer=c.answer,
                supported=(c.answer != "BADWORD"),
                unique=(c.answer != "BADWORD"),
                reason="bad" if c.answer == "BADWORD" else "ok",
                evidence=c.passage if c.answer != "BADWORD" else "",
                evidence_ok=(c.answer != "BADWORD"),
            )
            for c, _ in items
        }

    result = candidates.build_verified_puzzle_layout(
        pool=pool,
        choose_layout_fn=lambda lays: (lays[0], {w.answer: "direct" for w in lays[0].words}),
        clue_fn=fake_clue_fn,
        judge_fn=fake_judge_fn,
        seed=42,
        max_loops=3,
    )
    assert all(w.answer != "BADWORD" for w in result.layout.words)
    assert all(result.judge_results[w.answer].passed for w in result.layout.words)
    assert grid.validate_layout_with_checker(result.layout, news_date="2026-12-27") == []


def test_rebuild_loop_raises_when_no_all_verified_layout_exists() -> None:
    words = [
        ("WICKET", "sports"),
        ("MEDAL", "sports"),
        ("STRIKER", "sports"),
        ("ALBUM", "entertainment"),
        ("ACTOR", "entertainment"),
        ("SINGER", "entertainment"),
        ("BUDGET", "current_affairs"),
        ("MERGER", "current_affairs"),
    ]
    pool = [
        candidates.WordCandidate(
            answer=w,
            topic=t,
            article_id=f"a-{w}",
            source_title=f"Sample title {w}",
            source_url=f"https://example.com/{w.lower()}",
            published_date="2026-12-27",
            tier="H",
            article_len=300,
            freq_in_day=1,
            passage=f"Passage with {w.lower()}.",
        )
        for w, t in words
    ]

    with pytest.raises(RuntimeError, match="no valid layout|judge"):
        candidates.build_verified_puzzle_layout(
            pool=pool,
            choose_layout_fn=lambda lays: (lays[0], {w.answer: "direct" for w in lays[0].words}),
            clue_fn=lambda reqs: {c.answer: "Concrete news clue with safe wording" for c, _ in reqs},
            judge_fn=lambda items: {
                c.answer: candidates.JudgeResult(c.answer, supported=False, unique=False, reason="rejected")
                for c, _ in items
            },
            seed=42,
            max_loops=3,
            extra_loops=3,
        )
