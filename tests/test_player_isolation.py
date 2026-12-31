from __future__ import annotations

import json
from pathlib import Path

from crossword import creator, llm, news, player
from starter.check_puzzle import check as check_puzzle


def _sample_articles() -> list[news.Article]:
    return [
        news.Article(
            article_id="s1",
            title="Cricket headline alpha",
            url="https://ex.com/s1",
            source="ex",
            published_at_utc="2026-12-27T10:00:00Z",
            published_date="2026-12-27",
            topic="sports",
            text="SPORTSBODYSECRET cricket bowler claimed a final ball win in Pune.",
            word_count=260,
            provider="rss:ex",
        ),
        news.Article(
            article_id="e1",
            title="Film headline beta",
            url="https://ex.com/e1",
            source="ex",
            published_at_utc="2026-12-27T10:00:00Z",
            published_date="2026-12-27",
            topic="entertainment",
            text="ENTBODYSECRET director premiered a movie soundtrack at midnight.",
            word_count=260,
            provider="rss:ex",
        ),
        news.Article(
            article_id="c1",
            title="Economy headline gamma",
            url="https://ex.com/c1",
            source="ex",
            published_at_utc="2026-12-27T10:00:00Z",
            published_date="2026-12-27",
            topic="current_affairs",
            text="CABODYSECRET central bank discussed quarterly inflation forecast.",
            word_count=260,
            provider="rss:ex",
        ),
        news.Article(
            article_id="o1",
            title="Weather headline delta",
            url="https://ex.com/o1",
            source="ex",
            published_at_utc="2026-12-27T10:00:00Z",
            published_date="2026-12-27",
            topic="other",
            text="OTHERBODYSECRET coastal rain slowed commuter trains.",
            word_count=260,
            provider="rss:ex",
        ),
    ]


def _public_fixture() -> tuple[dict, dict[str, str]]:
    sample = json.loads(Path("starter/sample_puzzle.json").read_text(encoding="utf-8"))
    # Annotate with internal metadata (tier/style) that puzzle_public must strip.
    sample["meta"] = {w["id"]: {"tier": "H", "style": "indirect"} for w in sample["words"]}
    pub = creator.puzzle_public(sample)
    answers = {w["id"]: w["answer"] for w in sample["words"]}
    return pub, answers


def test_puzzle_public_strips_all_secret_fields() -> None:
    pub, answers = _public_fixture()
    dumped = json.dumps(pub)
    for forbidden_key in ("answer", "source", "topic", "tier", "style", "meta", "plays"):
        assert f'"{forbidden_key}"' not in dumped
    for ans in answers.values():
        assert ans not in dumped


def test_player_prompt_contains_no_answer_source_topic_tier_or_style(tmp_path: Path) -> None:
    pub, _ = _public_fixture()
    # Replace clues with neutral sentinel text and use unrelated articles.
    for w in pub["words"]:
        w["clue"] = f"Neutral description for slot {w['id']}"
    secrets = ["TRAILER", "WICKET", "ALBUM", "BUDGET", "MEDAL", "MERGER", "ACTOR", "SINGER"]
    secret_sources = ["https://example.com/news/", "Space drama trailer"]
    captured_prompts: list[str] = []

    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        prompt = payload["messages"][0]["content"]
        captured_prompts.append(prompt)
        guesses = [
            {"word": w["id"], "guess": "A" * w["length"], "confidence": 0.4}
            for w in pub["words"]
        ]
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": json.dumps({"guesses": guesses})}}],
                "usage": {"prompt_tokens": 500, "completion_tokens": 100, "total_tokens": 600},
            },
        )

    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key="test", post_fn=fake_post)
    corpus = player.build_corpus(_sample_articles(), "sports_fan")
    player.play_puzzle(
        puzzle_pub=pub,
        persona="sports_fan",
        corpus=corpus,
        client=client,
        model="qwen/qwen3.8-27b",
        answer_checker=lambda wid, guess: False,
        theta=0.5,
    )
    assert len(captured_prompts) == 1
    p = captured_prompts[0]
    for s in secrets + secret_sources:
        assert s not in p
    for field in ('"topic"', '"tier"', '"style"', '"source"', '"answer"'):
        assert field not in p
    # Token budget check: comfortably under 8,000 tokens
    assert (len(p) // 4) + player.MAX_OUTPUT_TOKENS < 8000


def test_sports_corpus_contains_no_body_text_of_non_sports_articles() -> None:
    corpus = player.build_corpus(_sample_articles(), "sports_fan")
    joined = "\n".join(doc.text for doc in corpus)
    assert "SPORTSBODYSECRET" in joined
    assert "ENTBODYSECRET" not in joined
    assert "CABODYSECRET" not in joined
    assert "OTHERBODYSECRET" not in joined
    assert "Film headline beta" in joined
    assert "Economy headline gamma" in joined
    assert "Weather headline delta" in joined


def test_player_has_no_memory_between_puzzles(tmp_path: Path) -> None:
    pub, _ = _public_fixture()
    prompts: list[str] = []

    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        prompts.append(payload["messages"][0]["content"])
        guesses = [{"word": w["id"], "guess": "A" * w["length"], "confidence": 0.2} for w in pub["words"]]
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": json.dumps({"guesses": guesses})}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            },
        )

    client1 = llm.GroqClient(cache_dir=tmp_path / "c1", api_key="test", post_fn=fake_post)
    client2 = llm.GroqClient(cache_dir=tmp_path / "c2", api_key="test", post_fn=fake_post)
    corpus = player.build_corpus(_sample_articles(), "entertainment_fan")
    r1 = player.play_puzzle(pub, "entertainment_fan", corpus, client1, "qwen/qwen3.8-27b", lambda w, g: False, theta=0.5)
    r2 = player.play_puzzle(pub, "entertainment_fan", corpus, client2, "qwen/qwen3.8-27b", lambda w, g: False, theta=0.5)
    assert prompts[0] == prompts[1]
    assert r1["play"] == r2["play"]


def test_batched_player_theta_cutoff_giveup_and_crossing_requery(tmp_path: Path) -> None:
    sample = json.loads(Path("starter/sample_puzzle.json").read_text(encoding="utf-8"))
    pub = creator.puzzle_public(sample)
    answers = {w["id"]: w["answer"] for w in sample["words"]}
    call_words: list[list[str]] = []

    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        content = payload["messages"][0]["content"]
        clue_part = content.split("Clues:\n", 1)[1]
        ids = [line.split()[1] for line in clue_part.splitlines() if line.startswith("- ") and " (" in line]
        call_words.append(ids)
        if len(call_words) == 1:
            guesses = [
                {"word": "1D", "guess": "TRAILER", "confidence": 0.95},
                {"word": "3A", "guess": "WRONG", "confidence": 0.50},
                {"word": "2D", "guess": "BADLEN", "confidence": 0.49},  # below THETA -> ""
                {"word": "4D", "guess": "ZZZZZZ", "confidence": 0.60},
                {"word": "5D", "guess": "ZZZZZ", "confidence": 0.55},
                {"word": "6D", "guess": "ZZZZZZ", "confidence": 0.52},
                {"word": "7A", "guess": "12345", "confidence": 0.80},  # non-alpha -> ""
                {"word": "8A", "guess": "ZZZZZZ", "confidence": 0.51},
            ]
        elif len(call_words) == 2:
            # Solving 1D (TRAILER) crosses 3A (ALBUM) -> re-query ONLY 3A.
            guesses = [{"word": "3A", "guess": "ALBUM", "confidence": 0.99}]
        else:
            # Solving 3A (ALBUM) crosses 4D (BUDGET) and 5D (MEDAL) -> re-query ONLY 4D & 5D.
            guesses = [
                {"word": "4D", "guess": "ZZZZZZ", "confidence": 0.60},
                {"word": "5D", "guess": "ZZZZZ", "confidence": 0.55},
            ]
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": json.dumps({"guesses": guesses})}}],
                "usage": {"prompt_tokens": 300, "completion_tokens": 100, "total_tokens": 400},
            },
        )

    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key="test", post_fn=fake_post)
    corpus = player.build_corpus(_sample_articles(), "sports_fan")
    out = player.play_puzzle(
        puzzle_pub=pub,
        persona="sports_fan",
        corpus=corpus,
        client=client,
        model="qwen/qwen3.8-27b",
        answer_checker=lambda wid, guess: guess == answers[wid],
        theta=0.5,
        max_calls=6,
    )
    # Initial call asks all 8; 1D reveals 3A; 3A reveals 4D and 5D.
    assert len(call_words[0]) == 8
    assert call_words[1] == ["3A"]
    assert call_words[2] == ["4D", "5D"]
    play = out["play"]
    # 1D hit -> 3A hit (after requery) -> 7A "" (miss 1) -> 4D wrong (miss 2) -> 5D wrong (miss 3 -> STOP!)
    assert play["words_solved"] == 2
    assert play["gave_up"] is True
    assert len(play["attempts"]) == 5

    # Verify checker accepts our play entry alongside dummy entries for other personas.
    sample["plays"] = [
        play,
        {"persona": "entertainment_fan", "attempts": [], "gave_up": False, "words_solved": 0},
        {"persona": "current_affairs_fan", "attempts": [], "gave_up": False, "words_solved": 0},
    ]
    assert check_puzzle(sample) == []


def test_fingerprint_is_stable_and_sensitive_to_theta() -> None:
    fp1 = player.compute_fingerprint(model="qwen/qwen3.8-27b", theta=0.5, top_k=2, max_passage_words=70, max_calls=6)
    fp2 = player.compute_fingerprint(model="qwen/qwen3.8-27b", theta=0.5, top_k=2, max_passage_words=70, max_calls=6)
    fp3 = player.compute_fingerprint(model="qwen/qwen3.8-27b", theta=0.6, top_k=2, max_passage_words=70, max_calls=6)
    assert fp1 == fp2
    assert fp1 != fp3


def test_player_rejects_guess_contradicting_crossing_pattern(tmp_path: Path) -> None:
    sample = json.loads(Path("starter/sample_puzzle.json").read_text(encoding="utf-8"))
    pub = creator.puzzle_public(sample)
    answers = {w["id"]: w["answer"] for w in sample["words"]}
    call_num = 0

    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        nonlocal call_num
        call_num += 1
        if call_num == 1:
            guesses = [
                {"word": "1D", "guess": "TRAILER", "confidence": 0.99},
                {"word": "3A", "guess": "WRONG", "confidence": 0.90},
                {"word": "2D", "guess": "ZZZZZZ", "confidence": 0.30},
                {"word": "4D", "guess": "ZZZZZZ", "confidence": 0.30},
                {"word": "5D", "guess": "ZZZZZ", "confidence": 0.30},
                {"word": "6D", "guess": "ZZZZZZ", "confidence": 0.30},
                {"word": "7A", "guess": "ZZZZZ", "confidence": 0.30},
                {"word": "8A", "guess": "ZZZZZZ", "confidence": 0.30},
            ]
        else:
            # 1D filled row 3 col 1 = 'A', so 3A pattern is "A____".
            # Model stubbornly returns "CRISP" (starts with C != A) -> code MUST turn it into ""!
            guesses = [{"word": "3A", "guess": "CRISP", "confidence": 0.95}]
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": json.dumps({"guesses": guesses})}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            },
        )

    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key="test", post_fn=fake_post)
    out = player.play_puzzle(
        puzzle_pub=pub,
        persona="sports_fan",
        corpus=player.build_corpus(_sample_articles(), "sports_fan"),
        client=client,
        model="qwen/qwen3.8-27b",
        answer_checker=lambda wid, guess: guess == answers[wid],
        theta=0.5,
        max_calls=6,
    )
    assert call_num == 2
    step_3a = next(s for s in out["trace"] if s["word"] == "3A")
    assert step_3a["pattern"] == "A____"
    assert step_3a["raw_guess"] == "CRISP"
    assert step_3a["pattern_ok"] is False
    assert step_3a["submitted"] == ""
    assert step_3a["correct"] is False
