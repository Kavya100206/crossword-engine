from __future__ import annotations

import hashlib
import json
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import feedparser
import requests
import trafilatura

IST = timezone(timedelta(hours=5, minutes=30))
USER_AGENT = "dubdub-crossword-engine/0.1 (news research; respects robots.txt)"
TOPICS = ("sports", "entertainment", "current_affairs", "other")
DEFAULT_CACHE_DIR = Path("data/news_cache")
DEFAULT_ARTICLES_DIR = Path("data/articles")
DEFAULT_SNAPSHOTS_DIR = Path("data/snapshots")
DEFAULT_SEEN_DAYS_PATH = Path("data/seen_days.json")
DEFAULT_MIN_WORDS = 250

# Verified direct publisher RSS feeds (built-in section topics -> 0 LLM tokens).
FEEDS: tuple[tuple[str, str, str, str], ...] = (
    ("indianexpress", "sports", "https://indianexpress.com/section/sports/feed/", "rss:indianexpress"),
    ("indianexpress", "entertainment", "https://indianexpress.com/section/entertainment/feed/", "rss:indianexpress"),
    ("indianexpress", "current_affairs", "https://indianexpress.com/section/india/feed/", "rss:indianexpress"),
    ("indianexpress", "current_affairs", "https://indianexpress.com/section/business/feed/", "rss:indianexpress"),
    ("indianexpress", "current_affairs", "https://indianexpress.com/section/technology/feed/", "rss:indianexpress"),
    ("guardian", "sports", "https://www.theguardian.com/sport/rss", "rss:guardian"),
    ("guardian", "entertainment", "https://www.theguardian.com/film/rss", "rss:guardian"),
    ("guardian", "entertainment", "https://www.theguardian.com/music/rss", "rss:guardian"),
    ("guardian", "current_affairs", "https://www.theguardian.com/world/rss", "rss:guardian"),
    ("guardian", "current_affairs", "https://www.theguardian.com/business/rss", "rss:guardian"),
    ("guardian", "current_affairs", "https://www.theguardian.com/technology/rss", "rss:guardian"),
    ("bbc", "sports", "https://feeds.bbci.co.uk/sport/rss.xml", "rss:bbc"),
    ("bbc", "entertainment", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml", "rss:bbc"),
    ("bbc", "current_affairs", "https://feeds.bbci.co.uk/news/world/rss.xml", "rss:bbc"),
    ("thehindu", "sports", "https://www.thehindu.com/sport/feeder/default.rss", "rss:thehindu"),
    ("thehindu", "entertainment", "https://www.thehindu.com/entertainment/feeder/default.rss", "rss:thehindu"),
    ("thehindu", "current_affairs", "https://www.thehindu.com/news/national/feeder/default.rss", "rss:thehindu"),
)

_PAYWALL_PATTERNS = (
    "subscribe to continue reading",
    "this article is for subscribers only",
    "sign in to continue reading",
    "already a subscriber",
    "premium content",
    "unlock this article",
)

_STOP_TITLE_WORDS = {"the", "a", "an", "in", "on", "at", "of", "for", "to", "and", "or", "with", "by", "from", "as", "is", "are", "was", "were", "live", "updates", "update", "news", "watch", "video"}


@dataclass(frozen=True)
class Article:
    article_id: str
    title: str
    url: str
    source: str
    published_at_utc: str
    published_date: str
    topic: str
    text: str
    word_count: int
    provider: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Article":
        return cls(**data)


def to_ist_date(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).date().isoformat()


def ist_day_utc_bounds(news_date: str) -> tuple[datetime, datetime]:
    d = date.fromisoformat(news_date)
    start_ist = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=IST)
    end_ist = datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=IST)
    return start_ist.astimezone(timezone.utc), end_ist.astimezone(timezone.utc)


def topic_from_hint(hint: str) -> str:
    h = hint.lower()
    if any(k in h for k in ("sport", "cricket", "football", "soccer", "tennis", "hockey", "f1", "golf", "badminton")):
        return "sports"
    if any(k in h for k in ("entertain", "film", "movie", "bollywood", "hollywood", "music", "celebr", "arts", "tv", "cinema")):
        return "entertainment"
    if any(k in h for k in ("politic", "business", "econom", "tech", "world", "india", "national", "policy", "market", "finance", "science")):
        return "current_affairs"
    return "other"


def _title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", title.lower())
    return {w for w in words if len(w) > 1 and w not in _STOP_TITLE_WORDS}


def is_paywalled(text: str) -> bool:
    sample = text[:2000].lower()
    hits = sum(1 for pat in _PAYWALL_PATTERNS if pat in sample)
    if hits >= 2:
        return True
    if hits == 1 and ("subscribe to continue reading" in sample or "subscribers only" in sample):
        return True
    return False


def dedup_articles(articles: list[Article], similarity_threshold: float = 0.75) -> list[Article]:
    # Prefer longer articles when near-duplicate titles appear.
    ranked = sorted(articles, key=lambda a: (-a.word_count, a.published_at_utc, a.article_id))
    kept: list[Article] = []
    kept_tokens: list[set[str]] = []
    seen_urls: set[str] = set()
    for art in ranked:
        norm_url = art.url.split("?", 1)[0].rstrip("/")
        if norm_url in seen_urls:
            continue
        toks = _title_tokens(art.title)
        duplicate = False
        if toks:
            for prev in kept_tokens:
                union = len(toks | prev)
                if union and (len(toks & prev) / union) >= similarity_threshold:
                    duplicate = True
                    break
        if duplicate:
            continue
        kept.append(art)
        kept_tokens.append(toks)
        seen_urls.add(norm_url)
    return sorted(kept, key=lambda a: (a.published_at_utc, a.article_id))


def filter_usable(
    articles: list[Article],
    news_date: str,
    min_words: int = DEFAULT_MIN_WORDS,
) -> list[Article]:
    valid: list[Article] = []
    for art in articles:
        if art.published_date != news_date:
            continue
        if not art.url.startswith("http"):
            continue
        if art.topic not in TOPICS:
            continue
        if art.word_count < min_words:
            continue
        if is_paywalled(art.text):
            continue
        valid.append(art)
    return dedup_articles(valid)


def count_after_hour_ist(articles: list[Article], news_date: str, hour: int = 18) -> int:
    count = 0
    for art in articles:
        try:
            dt = datetime.fromisoformat(art.published_at_utc.replace("Z", "+00:00"))
        except ValueError:
            continue
        ist_dt = dt.astimezone(IST)
        if ist_dt.date().isoformat() == news_date and ist_dt.hour >= hour:
            count += 1
    return count


def check_day_completeness(
    news_date: str,
    usable_articles: list[Article],
    now_ist: datetime | None = None,
    min_articles: int = 40,
    min_after_18: int = 5,
) -> tuple[bool, str]:
    d = date.fromisoformat(news_date)
    ready_at = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=IST) + timedelta(days=1, minutes=30)
    current = (now_ist or datetime.now(IST)).astimezone(IST)
    if current < ready_at:
        return False, f"day {news_date} not ended + 30 min yet (ready at {ready_at.isoformat()})"
    day_articles = [a for a in usable_articles if a.published_date == news_date]
    if len(day_articles) < min_articles:
        return False, f"day {news_date} has {len(day_articles)} usable articles (< {min_articles})"
    eve = count_after_hour_ist(day_articles, news_date, hour=18)
    if eve < min_after_18:
        return False, f"day {news_date} has {eve} articles after 18:00 IST (< {min_after_18})"
    return True, f"complete ({len(day_articles)} usable, {eve} after 18:00 IST)"


def load_seen_days(path: Path = DEFAULT_SEEN_DAYS_PATH) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def is_day_seen(news_date: str, path: Path = DEFAULT_SEEN_DAYS_PATH) -> bool:
    return news_date in load_seen_days(path)


def mark_day_seen(news_date: str, reason: str, path: Path = DEFAULT_SEEN_DAYS_PATH) -> None:
    data = load_seen_days(path)
    data[news_date] = {
        "reason": reason,
        "recorded_at_ist": datetime.now(IST).isoformat(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]


class RobotsCache:
    """Caches host robots.txt checks; fails closed only on explicit Disallow."""

    def __init__(self, cache_dir: Path = DEFAULT_CACHE_DIR, timeout_s: int = 10) -> None:
        self.cache_dir = cache_dir / "robots"
        self.timeout_s = timeout_s
        self._parsers: dict[str, RobotFileParser | None] = {}

    def can_fetch(self, url: str, user_agent: str = USER_AGENT) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._parsers:
            self._parsers[origin] = self._load_parser(origin)
        parser = self._parsers[origin]
        if parser is None:
            return True
        return parser.can_fetch(user_agent, url)

    def _load_parser(self, origin: str) -> RobotFileParser | None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self.cache_dir / f"{_sha(origin)}.txt"
        body: str | None = None
        if path.exists():
            body = path.read_text(encoding="utf-8")
        else:
            try:
                resp = requests.get(
                    f"{origin}/robots.txt",
                    headers={"User-Agent": USER_AGENT},
                    timeout=self.timeout_s,
                )
                if resp.status_code == 200:
                    body = resp.text
                else:
                    body = ""
                path.write_text(body, encoding="utf-8")
            except requests.RequestException:
                return None
        if not body:
            return None
        rp = RobotFileParser()
        rp.parse(body.splitlines())
        return rp


def _parse_entry_datetime(entry: Any) -> datetime | None:
    raw = entry.get("published") or entry.get("updated")
    if raw:
        try:
            dt = parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except (TypeError, ValueError):
            pass
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        return datetime(*parsed[:6], tzinfo=timezone.utc)
    return None


def _fetch_feed_bytes(url: str, cache_dir: Path, refresh: bool = False, timeout_s: int = 15) -> bytes | None:
    feed_dir = cache_dir / "feeds"
    feed_dir.mkdir(parents=True, exist_ok=True)
    cache_path = feed_dir / f"{_sha(url)}.xml"
    if cache_path.exists() and not refresh:
        return cache_path.read_bytes()
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout_s)
        if resp.status_code != 200:
            return cache_path.read_bytes() if cache_path.exists() else None
        cache_path.write_bytes(resp.content)
        return resp.content
    except requests.RequestException:
        return cache_path.read_bytes() if cache_path.exists() else None


def _fetch_article_text(
    url: str,
    cache_dir: Path,
    robots: RobotsCache,
    last_host_hit: dict[str, float],
    delay_s: float = 0.25,
    timeout_s: int = 15,
) -> str | None:
    art_dir = cache_dir / "articles"
    art_dir.mkdir(parents=True, exist_ok=True)
    cache_path = art_dir / f"{_sha(url)}.json"
    if cache_path.exists():
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return data.get("text")

    if not robots.can_fetch(url):
        cache_path.write_text(json.dumps({"url": url, "blocked": "robots", "text": None}), encoding="utf-8")
        return None

    host = urlparse(url).netloc
    elapsed = time.monotonic() - last_host_hit.get(host, 0.0)
    if elapsed < delay_s:
        time.sleep(delay_s - elapsed)
    last_host_hit[host] = time.monotonic()

    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout_s)
        if resp.status_code != 200:
            cache_path.write_text(json.dumps({"url": url, "status": resp.status_code, "text": None}), encoding="utf-8")
            return None
        text = trafilatura.extract(
            resp.text,
            include_comments=False,
            include_tables=False,
            favor_precision=True,
        )
    except requests.RequestException:
        return None

    cleaned = (text or "").strip()
    cache_path.write_text(
        json.dumps({"url": url, "text": cleaned or None, "word_count": len(cleaned.split())}, ensure_ascii=False),
        encoding="utf-8",
    )
    return cleaned or None


def collect_feed_items(
    days: list[str],
    cache_dir: Path = DEFAULT_CACHE_DIR,
    refresh_feeds: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    day_set = set(days)
    by_day: dict[str, list[dict[str, Any]]] = {d: [] for d in days}
    seen_url_day: set[tuple[str, str]] = set()
    for source, topic, feed_url, provider in FEEDS:
        raw = _fetch_feed_bytes(feed_url, cache_dir=cache_dir, refresh=refresh_feeds)
        if not raw:
            continue
        parsed = feedparser.parse(raw)
        for entry in parsed.entries:
            link = str(entry.get("link") or "").strip()
            title = str(entry.get("title") or "").strip()
            if not link.startswith("http") or not title:
                continue
            dt_utc = _parse_entry_datetime(entry)
            if dt_utc is None:
                continue
            ist_d = to_ist_date(dt_utc)
            if ist_d not in day_set:
                continue
            norm = (link.split("?", 1)[0].rstrip("/"), ist_d)
            if norm in seen_url_day:
                continue
            seen_url_day.add(norm)
            by_day[ist_d].append(
                {
                    "title": title,
                    "url": link,
                    "source": source,
                    "topic": topic,
                    "published_at_utc": dt_utc.isoformat().replace("+00:00", "Z"),
                    "published_date": ist_d,
                    "provider": provider,
                }
            )
    return by_day


def fetch_days(
    days: list[str],
    cache_dir: Path = DEFAULT_CACHE_DIR,
    articles_dir: Path = DEFAULT_ARTICLES_DIR,
    max_per_topic: int = 35,
    refresh_feeds: bool = False,
    min_store_words: int = 100,
) -> dict[str, list[Article]]:
    """Fetch, extract, and cache articles per IST day from direct publisher RSS feeds."""
    by_day_items = collect_feed_items(days, cache_dir=cache_dir, refresh_feeds=refresh_feeds)
    robots = RobotsCache(cache_dir=cache_dir)
    last_host_hit: dict[str, float] = {}
    results: dict[str, list[Article]] = {}

    articles_dir.mkdir(parents=True, exist_ok=True)
    for day in days:
        items = by_day_items.get(day, [])
        # Interleave sources per topic so one feed does not fill the entire cap.
        topic_buckets: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for item in items:
            t = item["topic"]
            s = item["source"]
            topic_buckets.setdefault(t, {}).setdefault(s, []).append(item)

        articles: list[Article] = []
        for topic, source_map in topic_buckets.items():
            ordered: list[dict[str, Any]] = []
            max_len = max((len(v) for v in source_map.values()), default=0)
            for idx in range(max_len):
                for s in sorted(source_map):
                    if idx < len(source_map[s]):
                        ordered.append(source_map[s][idx])

            kept_for_topic = 0
            for item in ordered:
                if kept_for_topic >= max_per_topic:
                    break
                text = _fetch_article_text(
                    item["url"],
                    cache_dir=cache_dir,
                    robots=robots,
                    last_host_hit=last_host_hit,
                )
                if not text:
                    continue
                wc = len(text.split())
                if wc < min_store_words or is_paywalled(text):
                    continue
                art = Article(
                    article_id=f"{day}-{_sha(item['url'])[:10]}",
                    title=item["title"],
                    url=item["url"],
                    source=item["source"],
                    published_at_utc=item["published_at_utc"],
                    published_date=day,
                    topic=topic,
                    text=text,
                    word_count=wc,
                    provider=item["provider"],
                )
                articles.append(art)
                kept_for_topic += 1

        articles = dedup_articles(articles)
        out_path = articles_dir / f"{day}.json"
        out_path.write_text(
            json.dumps([a.to_dict() for a in articles], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        results[day] = articles
    return results


def summarize_day(news_date: str, articles: list[Article], min_words: int = DEFAULT_MIN_WORDS) -> dict[str, Any]:
    usable = filter_usable(articles, news_date, min_words=min_words)
    by_topic = Counter(a.topic for a in usable)
    by_provider = Counter(a.provider for a in usable)
    eve = count_after_hour_ist(usable, news_date, hour=18)
    ok, reason = check_day_completeness(news_date, usable)
    verified_ist = sum(1 for a in usable if a.published_date == news_date)
    return {
        "news_date": news_date,
        "min_words": min_words,
        "total": len(usable),
        "sports": by_topic.get("sports", 0),
        "entertainment": by_topic.get("entertainment", 0),
        "current_affairs": by_topic.get("current_affairs", 0),
        "other": by_topic.get("other", 0),
        "after_18_ist": eve,
        "ist_verified": verified_ist,
        "providers": dict(sorted(by_provider.items())),
        "complete": ok,
        "status": reason,
    }


def load_articles_file(path: Path) -> list[Article]:
    if not path.exists():
        raise FileNotFoundError(
            f"Missing article data: {path}. "
            "Unpack dev_replay_bundle.tar.gz into data/ to replay 2026-12-25..29 offline, "
            "or run 'python -m crossword fetch --days <YYYY-MM-DD>' for recent dates "
            "(or 'snapshot <YYYY-MM-DD>' for complete final days)."
        )
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Article.from_dict(item) for item in raw]


def day_ready_time_ist(news_date: str) -> datetime:
    d = date.fromisoformat(news_date)
    return datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=IST) + timedelta(days=1, minutes=30)


def snapshot_day(
    news_date: str,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    snapshots_dir: Path = DEFAULT_SNAPSHOTS_DIR,
    seen_days_path: Path = DEFAULT_SEEN_DAYS_PATH,
    min_words: int = DEFAULT_MIN_WORDS,
    max_per_topic: int = 35,
    now_ist: datetime | None = None,
    fetch_fn: Any | None = None,
) -> dict[str, Any]:
    """Save feed items and article text for one complete, unseen IST day without marking it seen."""
    if is_day_seen(news_date, path=seen_days_path):
        raise ValueError(f"refusing snapshot: day {news_date} is already in seen_days.json")

    current = (now_ist or datetime.now(IST)).astimezone(IST)
    ready_at = day_ready_time_ist(news_date)
    if current < ready_at:
        raise ValueError(
            f"refusing snapshot: day {news_date} not ended + 30 min yet (ready at {ready_at.isoformat()})"
        )

    if fetch_fn is None:
        fetched = fetch_days(
            [news_date],
            cache_dir=cache_dir,
            articles_dir=snapshots_dir / "_raw",
            max_per_topic=max_per_topic,
            refresh_feeds=True,
            min_store_words=100,
        )[news_date]
    else:
        fetched = fetch_fn(news_date)

    usable = filter_usable(fetched, news_date, min_words=min_words)
    ok, reason = check_day_completeness(news_date, usable, now_ist=current)
    if not ok:
        raise ValueError(f"refusing snapshot: {reason}")

    snapshots_dir.mkdir(parents=True, exist_ok=True)
    snap_path = snapshots_dir / f"{news_date}.json"
    snap_path.write_text(
        json.dumps([a.to_dict() for a in fetched], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return summarize_day(news_date, fetched, min_words=min_words)


def load_day_for_final(
    news_date: str,
    snapshots_dir: Path = DEFAULT_SNAPSHOTS_DIR,
    articles_dir: Path = DEFAULT_ARTICLES_DIR,
    seen_days_path: Path = DEFAULT_SEEN_DAYS_PATH,
    min_words: int = DEFAULT_MIN_WORDS,
    now_ist: datetime | None = None,
) -> list[Article]:
    """Load articles for run-final (prefers snapshot); refuses seen or incomplete days."""
    if is_day_seen(news_date, path=seen_days_path):
        raise ValueError(f"refusing final day: {news_date} is already in seen_days.json")

    snap_path = snapshots_dir / f"{news_date}.json"
    art_path = articles_dir / f"{news_date}.json"
    if snap_path.exists():
        raw = load_articles_file(snap_path)
    elif art_path.exists():
        raw = load_articles_file(art_path)
    else:
        raise FileNotFoundError(f"no snapshot or cached articles found for {news_date}")

    usable = filter_usable(raw, news_date, min_words=min_words)
    ok, reason = check_day_completeness(news_date, usable, now_ist=now_ist)
    if not ok:
        raise ValueError(f"refusing final day: {reason}")
    return usable
