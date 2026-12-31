from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from crossword import news

IST = timezone(timedelta(hours=5, minutes=30))


def test_ist_date_conversion_handles_utc_midnight_boundary() -> None:
    # 2026-12-26 18:29:59 UTC is 2026-12-26 23:59:59 IST
    before = datetime(2026, 12, 26, 18, 29, 59, tzinfo=timezone.utc)
    # 2026-12-26 18:30:00 UTC is 2026-12-27 00:00:00 IST
    after = datetime(2026, 12, 26, 18, 30, 0, tzinfo=timezone.utc)
    assert news.to_ist_date(before) == "2026-12-26"
    assert news.to_ist_date(after) == "2026-12-27"


def test_ist_day_utc_bounds() -> None:
    start_utc, end_utc = news.ist_day_utc_bounds("2026-12-27")
    assert start_utc == datetime(2026, 12, 26, 18, 30, 0, tzinfo=timezone.utc)
    assert end_utc == datetime(2026, 12, 27, 18, 29, 59, tzinfo=timezone.utc)


def test_dedup_titles_removes_near_duplicates() -> None:
    a1 = news.Article(
        article_id="1",
        title="India win thriller by 5 runs against Australia!",
        url="https://example.com/a1",
        source="ex1",
        published_at_utc="2026-12-27T10:00:00Z",
        published_date="2026-12-27",
        topic="sports",
        text="word " * 420,
        word_count=420,
        provider="gdelt",
    )
    a2 = news.Article(
        article_id="2",
        title="India win thriller by 5 runs against Australia - Live Updates",
        url="https://example.org/a2",
        source="ex2",
        published_at_utc="2026-12-27T10:05:00Z",
        published_date="2026-12-27",
        topic="sports",
        text="word " * 300,
        word_count=300,
        provider="gdelt",
    )
    a3 = news.Article(
        article_id="3",
        title="RBI holds repo rate steady in quarterly review",
        url="https://example.net/a3",
        source="ex3",
        published_at_utc="2026-12-27T11:00:00Z",
        published_date="2026-12-27",
        topic="current_affairs",
        text="word " * 450,
        word_count=450,
        provider="gdelt",
    )
    deduped = news.dedup_articles([a1, a2, a3])
    assert [a.article_id for a in deduped] == ["1", "3"]


def test_filter_usable_rejects_wrong_date_paywall_and_short_text() -> None:
    good_400 = news.Article(
        article_id="1",
        title="Championship final highlights",
        url="https://example.com/1",
        source="ex",
        published_at_utc="2026-12-27T10:00:00Z",
        published_date="2026-12-27",
        topic="sports",
        text="cricket match report " * 150,
        word_count=450,
        provider="rss",
    )
    good_250 = news.Article(
        article_id="2",
        title="Director announces new film",
        url="https://example.com/2",
        source="ex",
        published_at_utc="2026-12-27T11:00:00Z",
        published_date="2026-12-27",
        topic="entertainment",
        text="cinema studio release " * 100,
        word_count=300,
        provider="rss",
    )
    wrong_date = news.Article(
        article_id="3",
        title="Old politics piece",
        url="https://example.com/3",
        source="ex",
        published_at_utc="2026-12-26T10:00:00Z",
        published_date="2026-12-26",
        topic="current_affairs",
        text="minister policy bill " * 150,
        word_count=450,
        provider="rss",
    )
    paywalled = news.Article(
        article_id="4",
        title="Exclusive report",
        url="https://example.com/4",
        source="ex",
        published_at_utc="2026-12-27T12:00:00Z",
        published_date="2026-12-27",
        topic="current_affairs",
        text="Subscribe to continue reading this article. " * 90,
        word_count=540,
        provider="rss",
    )
    assert [a.article_id for a in news.filter_usable([good_400, good_250, wrong_date, paywalled], "2026-12-27", min_words=400)] == ["1"]
    assert [a.article_id for a in news.filter_usable([good_400, good_250, wrong_date, paywalled], "2026-12-27", min_words=250)] == ["1", "2"]


def _make_day_articles(news_date: str, total: int, after_18: int) -> list[news.Article]:
    out: list[news.Article] = []
    for i in range(total):
        if i < after_18:
            # 19:00 IST = 13:30 UTC
            ts = f"{news_date}T13:30:00Z"
        else:
            # 10:00 IST = 04:30 UTC
            ts = f"{news_date}T04:30:00Z"
        out.append(
            news.Article(
                article_id=str(i),
                title=f"Unique story number {i} on topic {i % 3}",
                url=f"https://example.com/{i}",
                source="ex",
                published_at_utc=ts,
                published_date=news_date,
                topic=("sports", "entertainment", "current_affairs")[i % 3],
                text="word " * 400,
                word_count=400,
                provider="rss",
            )
        )
    return out


def test_day_completeness_time_and_sanity_gates() -> None:
    day = "2026-12-30"
    good = _make_day_articles(day, total=40, after_18=5)

    # 00:29 IST on 2026-12-31 is TOO early (need +30 min)
    early = datetime(2026, 12, 31, 0, 29, 0, tzinfo=IST)
    ok_early, reason_early = news.check_day_completeness(day, good, now_ist=early)
    assert ok_early is False
    assert "30 min" in reason_early or "not ended" in reason_early

    # 00:31 IST on 2026-12-31 passes with >=40 and >=5 evening articles
    ready = datetime(2026, 12, 31, 0, 31, 0, tzinfo=IST)
    ok_ready, reason_ready = news.check_day_completeness(day, good, now_ist=ready)
    assert ok_ready is True, reason_ready

    # Thin article count fails
    thin = _make_day_articles(day, total=39, after_18=5)
    ok_thin, reason_thin = news.check_day_completeness(day, thin, now_ist=ready)
    assert ok_thin is False
    assert "40" in reason_thin

    # Too few after-18:00 IST articles fails
    no_eve = _make_day_articles(day, total=45, after_18=4)
    ok_eve, reason_eve = news.check_day_completeness(day, no_eve, now_ist=ready)
    assert ok_eve is False
    assert "18:00" in reason_eve


def test_seen_days_ledger(tmp_path: Path) -> None:
    ledger_path = tmp_path / "seen_days.json"
    assert news.load_seen_days(ledger_path) == {}
    news.mark_day_seen("2026-12-25", reason="dev", path=ledger_path)
    seen = news.load_seen_days(ledger_path)
    assert "2026-12-25" in seen
    assert seen["2026-12-25"]["reason"] == "dev"
    assert news.is_day_seen("2026-12-25", path=ledger_path) is True
    assert news.is_day_seen("2026-12-31", path=ledger_path) is False


def test_normalize_topic_from_section() -> None:
    assert news.topic_from_hint("cricket") == "sports"
    assert news.topic_from_hint("Football News") == "sports"
    assert news.topic_from_hint("Bollywood & Films") == "entertainment"
    assert news.topic_from_hint("Music") == "entertainment"
    assert news.topic_from_hint("Business & Economy") == "current_affairs"
    assert news.topic_from_hint("Technology") == "current_affairs"
    assert news.topic_from_hint("Politics") == "current_affairs"
    assert news.topic_from_hint("Recipes") == "other"


def test_robots_cache_blocks_disallowed_path(tmp_path: Path) -> None:
    robots = news.RobotsCache(cache_dir=tmp_path / "cache")
    origin = "https://blocked.example"
    robots.cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = robots.cache_dir / f"{news._sha(origin)}.txt"
    cache_file.write_text("User-agent: *\nDisallow: /private/\n", encoding="utf-8")

    assert robots.can_fetch("https://blocked.example/private/story") is False
    assert robots.can_fetch("https://blocked.example/public/story") is True
