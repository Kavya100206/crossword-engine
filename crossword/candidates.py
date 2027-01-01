from __future__ import annotations

import json
import re
import time
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from crossword import grid, llm, news

STOPWORDS = {
    "THE", "AND", "FOR", "THAT", "THIS", "WITH", "FROM", "HAVE", "HAS", "HAD",
    "WAS", "WERE", "ARE", "BUT", "NOT", "YOU", "YOUR", "ALL", "CAN", "HER",
    "HIS", "OUR", "OUT", "ONE", "TWO", "THREE", "WHO", "WHAT", "WHEN", "WHERE",
    "WHICH", "WHILE", "WILL", "WOULD", "COULD", "SHOULD", "ABOUT", "AFTER",
    "BEFORE", "INTO", "OVER", "UNDER", "THEN", "THAN", "THEM", "THEY", "THEIR",
    "THERE", "HERE", "SOME", "MORE", "MOST", "SUCH", "ONLY", "ALSO", "BEEN",
    "BEING", "SAID", "SAYS", "JUST", "LIKE", "MADE", "MAKE", "MANY", "MUCH",
    "VERY", "WELL", "EVEN", "STILL", "NEW", "NOW", "DAY", "YEAR", "TIME",
    "NEWS", "REPORT", "UPDATE", "TODAY", "YESTERDAY", "TOMORROW", "HOW", "ITS",
}

STALE_WORDS = ("current", "latest", "new", "now", "today", "yesterday", "tomorrow")
_DATE_HINT_RE = re.compile(
    r"\b(?:20\d{2}|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|"
    r"january|february|march|april|june|july|august|september|october|november|december|"
    r"\d{1,2}/\d{1,2})\b",
    flags=re.IGNORECASE,
)
_UNICODE_ASCII_MAP = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u00a0": " ",
        "\u202f": " ",
        "\u2009": " ",
        "\u2026": "...",
    }
)


def normalize_clue_ascii(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_UNICODE_ASCII_MAP)).strip()


def _norm_for_verbatim(text: str) -> str:
    return normalize_clue_ascii(_strip_accents(text)).lower()


# Generic filler words rejected as standalone crossword answers across all levels.
GENERIC_ANSWERS = {
    "SPORTS", "SPORT", "SEASON", "BEST", "TRENDS", "TREND",
    "THING", "THINGS", "STUFF", "PEOPLE", "PERSON", "PLACE", "PLACES",
    "ISSUE", "ISSUES", "TOPIC", "TOPICS", "VIDEO", "VIDEOS", "PHOTO", "PHOTOS",
    "IMAGE", "IMAGES", "ARTICLE", "STORY", "STORIES", "ITEM", "ITEMS",
    "POINT", "POINTS", "LEVEL", "LEVELS", "GROUP", "GROUPS", "AREAS", "FACT", "FACTS",
    "TIMES", "WATCH",
}

# Titles that should not become standalone crossword answers when strict quality is active.
TITLE_WORDS = {
    "SHEIKH", "SHRI", "SMT", "DR", "MR", "MRS", "MS", "PROF", "GEN", "COL",
    "CAPT", "LORD", "LADY", "SIR", "KING", "QUEEN", "PRINCE", "PRINCESS",
    "PANDIT", "SWAMI", "MAULANA", "BABA",
}

_CLUE_META_BAN_RE = re.compile(r"\b(?:passage|narrator|mentioned)\b", flags=re.IGNORECASE)

# Explicit multi-word place/entity fragments that should not become standalone answers.
MULTI_WORD_FRAGMENTS = {
    "SRI", "LANKA", "SAO", "SAN", "LOS", "LAS", "HONG", "KONG", "COSTA", "RICA",
    "SAUDI", "ARABIA", "BIGG", "BOSS", "TAMIL", "NADU", "PRADESH", "ZEALAND",
}

_NON_PERSON_PHRASE_WORDS = {
    "THE", "AND", "FOR", "IN", "ON", "AT", "OF", "TO", "NEW", "OLD", "SOUTH", "NORTH",
    "EAST", "WEST", "CENTRAL", "INDIA", "INDIAN", "SRI", "LANKA", "UNITED", "STATES",
    "KINGDOM", "DELHI", "MUMBAI", "PUNE", "CHENNAI", "KOLKATA", "BENGALURU", "KASHMIR",
    "SRINAGAR", "KATRA", "JAMMU", "ASSAM", "MEGHALAYA", "KARNATAKA", "MYSURU", "PARIS",
    "LONDON", "ISTANBUL", "EUROPE", "ASIA", "WORLD", "CUP", "SUPER", "LEAGUE", "PREMIER",
    "GRAND", "SLAM", "SERIES", "MATCH", "TEST", "TOUR", "OPEN", "CHAMPIONSHIP", "FINAL",
    "MINISTER", "DEFENCE", "RAILWAY", "RAILWAYS", "BOARD", "COURT", "HIGH", "SUPREME",
    "POLICE", "ARMY", "NAVY", "FORCE", "REGIMENT", "SIKH", "HINDU", "MUSLIM", "PARTY",
    "CONGRESS", "SENATE", "PARLIAMENT", "CABINET", "BANK", "RESERVE", "STUDIO", "STUDIOS",
    "FILMS", "FILM", "PICTURES", "MUSIC", "SHOW", "BIGG", "BOSS", "PUJA", "DURGA",
    "TUESDAY", "MONDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY",
    "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
    "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER", "CHRISTMAS", "DIWALI", "VANDE",
    "BHARAT", "EXPRESS", "GUARDIAN", "HINDU", "TIMES", "BBC", "NEWS", "CAPTAIN",
    "ACTOR", "DIRECTOR", "SINGER", "COACH", "PRESIDENT", "CHIEF", "EXECUTIVE",
    "FORMER", "SENIOR", "OFFICIAL", "NATIVE", "AMERICAN", "RESERVATION", "MAJOR",
    "KANG", "CONQUERER", "CONQUEROR", "AVENGERS", "DOOMSDAY", "RAMAYANA", "TIRUMALA",
    "TIRUPATI", "PAKISTAN", "ENGLAND", "WALES", "AUSTRALIA", "ZIMBABWE", "BANGLADESH",
    "NEPAL", "BHUTAN", "CHINA", "JAPAN", "FRANCE", "GERMANY", "SPAIN", "ITALY",
    "BRAZIL", "RUSSIA", "UKRAINE", "IRAN", "ISRAEL", "AMERICA", "CANADA", "MEXICO",
    "HOLLYWOOD", "BOLLYWOOD", "TELUGU", "TAMIL", "MALAYALAM", "KANNADA", "HINDI",
    "MARVEL", "DISNEY", "NETFLIX", "SPOTIFY", "APPLE", "GOOGLE", "AMAZON", "META",
    "TWITTER", "INSTAGRAM", "YOUTUBE", "RED", "CHILLIES", "PRIME", "FOCUS", "CRICKET",
    "FOOTBALL", "TENNIS", "HOCKEY", "CHESS", "BASKETBALL", "OLYMPIC", "OLYMPICS",
}

_CAP_SPAN_RE = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b")


def extract_name_info(answer: str, text: str) -> tuple[bool, tuple[str, ...], str]:
    """Detect whether answer belongs to a multi-word person name, shared keys, and first/surname role."""
    ans_u = answer.upper()
    if ans_u in _NON_PERSON_PHRASE_WORDS:
        return False, (), ""
    # Also exclude lowercase common nouns (e.g. 'tribe', 'pandal', 'laddus', 'jazz').
    body = _strip_accents(text)
    if not re.search(rf"\b{re.escape(answer.title())}\b", body):
        return False, (), ""
    if re.search(rf"\b{re.escape(answer.lower())}\b", body):
        # If it frequently appears lowercase as a common noun, do not treat it as a person name.
        cap_hits = len(re.findall(rf"\b{re.escape(answer.title())}\b", body))
        low_hits = len(re.findall(rf"\b{re.escape(answer.lower())}\b", body))
        if low_hits >= cap_hits:
            return False, (), ""

    keys: set[str] = set()
    first_votes = 0
    surname_votes = 0
    for m in _CAP_SPAN_RE.finditer(body):
        toks = [t.upper() for t in m.group(1).split()]
        if ans_u not in toks:
            continue
        # Require at least one other capitalized word that is not a known non-person term.
        others = [t for t in toks if t != ans_u and t not in _NON_PERSON_PHRASE_WORDS]
        if not others:
            continue
        # Pairwise canonical keys so Virat Kohli <-> Shah Rukh Khan links stay exact.
        for other in others:
            pair = sorted((ans_u, other))
            keys.add(f"person:{pair[0]}_{pair[1]}")
        if len(toks) >= 2:
            if toks[0] == ans_u:
                first_votes += 1
            if toks[-1] == ans_u:
                surname_votes += 1

    name_role = ""
    if first_votes > 0 and surname_votes == 0:
        name_role = "first"
    elif surname_votes > 0 and first_votes == 0:
        name_role = "surname"
    return bool(keys), tuple(sorted(keys)), name_role


def is_multiword_fragment(answer: str, text: str) -> bool:
    """Return True for non-person multi-word fragments like SRI in Sri Lanka."""
    ans_u = answer.upper()
    if ans_u not in MULTI_WORD_FRAGMENTS:
        return False
    body = _strip_accents(text)
    # Drop if it appears inside a capitalized multi-word phrase (e.g. 'Sri Lanka').
    for m in _CAP_SPAN_RE.finditer(body):
        if ans_u in [t.upper() for t in m.group(1).split()]:
            return True
    return False


@dataclass(frozen=True)
class WordCandidate:
    answer: str
    topic: str
    article_id: str
    source_title: str
    source_url: str
    published_date: str
    tier: str  # "H" (headline) or "B" (body only)
    article_len: int
    freq_in_day: int
    passage: str
    is_person_name: bool = False
    name_keys: tuple[str, ...] = ()
    name_role: str = ""  # "first", "surname", or ""

    def to_grid_candidate(self) -> grid.Candidate:
        norm_url = self.source_url.split("?", 1)[0].rstrip("/")
        conflicts = (f"url:{norm_url}", *self.name_keys)
        return grid.Candidate(
            answer=self.answer,
            topic=self.topic,
            meta={"candidate": self},
            conflict_keys=conflicts,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WordCandidate":
        d = dict(data)
        if "name_keys" in d and isinstance(d["name_keys"], list):
            d["name_keys"] = tuple(d["name_keys"])
        return cls(**d)


@dataclass(frozen=True)
class JudgeResult:
    answer: str
    supported: bool
    unique: bool
    reason: str
    evidence: str = ""
    evidence_ok: bool = True

    @property
    def passed(self) -> bool:
        return self.supported and self.unique and self.evidence_ok


@dataclass(frozen=True)
class VerifiedLayoutResult:
    layout: grid.Layout
    clues: dict[str, str]
    styles: dict[str, str]
    judge_results: dict[str, JudgeResult]
    loops_used: int
    banned: list[str]
    rejected_events: list[dict[str, str]] = field(default_factory=list)


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_answer(raw: str) -> str:
    return re.sub(r"[^A-Za-z]", "", _strip_accents(raw)).upper()


def _whole_word_pattern(answer: str) -> re.Pattern[str]:
    return re.compile(rf"\b{re.escape(answer)}\b", flags=re.IGNORECASE)


def extract_passage(text: str, answer: str, window_words: int = 180) -> str:
    """Return a clean passage centered on the first whole-word mention of answer."""
    words = text.split()
    if len(words) <= window_words:
        return " ".join(words)
    pat = _whole_word_pattern(answer)
    match = pat.search(_strip_accents(text))
    if match:
        char_pos = match.start()
        stripped = _strip_accents(text)
        prefix_words = len(stripped[:char_pos].split())
        target_idx = min(max(0, prefix_words), len(words) - 1)
    else:
        target_idx = 0
    half = window_words // 2
    start = max(0, target_idx - half)
    end = min(len(words), start + window_words)
    start = max(0, end - window_words)
    return " ".join(words[start:end])


def verify_proposals(
    raw_proposals: Sequence[dict[str, Any]],
    articles: Sequence[news.Article],
    news_date: str,
    passage_words: int = 180,
    strict_quality: bool = False,
) -> tuple[list[WordCandidate], dict[str, int]]:
    """Verify LLM answer proposals with deterministic code and count rejections."""
    art_by_id = {a.article_id: a for a in articles}
    all_headlines = [a.title for a in articles if a.published_date == news_date]
    all_texts = [f"{a.title}\n{a.text}" for a in articles if a.published_date == news_date]

    rejections: Counter[str] = Counter()
    seen: set[str] = set()
    kept: list[WordCandidate] = []

    for item in raw_proposals:
        if not isinstance(item, dict):
            rejections["bad_schema"] += 1
            continue
        raw_ans = str(item.get("answer") or "")
        aid = str(item.get("article_id") or "")
        ans = normalize_answer(raw_ans)
        if not re.fullmatch(r"[A-Z]{3,9}", ans):
            rejections["bad_format"] += 1
            continue
        if ans in STOPWORDS:
            rejections["stopword"] += 1
            continue
        if strict_quality and ans in TITLE_WORDS:
            rejections["title_word"] += 1
            continue
        if strict_quality and ans in GENERIC_ANSWERS:
            rejections["generic_answer"] += 1
            continue
        if ans in seen:
            rejections["duplicate"] += 1
            continue
        art = art_by_id.get(aid)
        if art is None:
            rejections["unknown_article"] += 1
            continue
        if art.published_date != news_date:
            rejections["wrong_date"] += 1
            continue
        if not art.url.startswith("http"):
            rejections["bad_url"] += 1
            continue
        pat = _whole_word_pattern(ans)
        in_body = bool(pat.search(_strip_accents(art.text)))
        in_own_title = bool(pat.search(_strip_accents(art.title)))
        if not in_body:
            rejections["headline_only" if in_own_title else "not_in_article"] += 1
            continue
        if is_multiword_fragment(ans, f"{art.title}. {art.text}"):
            rejections["name_fragment"] += 1
            continue

        is_person, name_keys, name_role = extract_name_info(ans, f"{art.title}. {art.text}")
        in_headline = any(pat.search(_strip_accents(h)) for h in all_headlines)
        freq = sum(1 for t in all_texts if pat.search(_strip_accents(t)))
        # Center passage strictly on the body sentence containing the answer, never the headline.
        passage = extract_passage(art.text, ans, window_words=passage_words)
        kept.append(
            WordCandidate(
                answer=ans,
                topic=art.topic,
                article_id=art.article_id,
                source_title=art.title,
                source_url=art.url,
                published_date=art.published_date,
                tier="H" if in_headline else "B",
                article_len=art.word_count,
                freq_in_day=freq,
                passage=passage,
                is_person_name=is_person,
                name_keys=name_keys,
                name_role=name_role,
            )
        )
        seen.add(ans)

    return kept, dict(sorted(rejections.items()))


def check_clue(
    answer: str,
    clue: str,
    min_len: int = 20,
    max_len: int = 110,
    forbidden_answers: Sequence[str] | None = None,
    is_person_name: bool = False,
    name_role: str = "",
    strict_quality: bool = False,
) -> list[str]:
    """Deterministic clue checks reusing starter/check_puzzle.py substring rule."""
    errs: list[str] = []
    text = normalize_clue_ascii(clue)
    if len(text) < min_len or len(text) > max_len:
        errs.append(f"clue length {len(text)} outside [{min_len}, {max_len}]")
    # Exact rule from starter/check_puzzle.py
    stripped_alpha = re.sub(r"[^a-z]", "", text.lower())
    if answer.lower() in stripped_alpha:
        errs.append("clue contains the answer")
    if forbidden_answers:
        ans_u = answer.upper()
        for other in forbidden_answers:
            other_u = other.upper()
            if other_u == ans_u:
                continue
            if _whole_word_pattern(other_u).search(text):
                errs.append(f"clue contains another grid answer: {other_u}")
                break
    low = text.lower()
    has_first = "first name" in low
    has_surname = "surname" in low
    if is_person_name and not has_first and not has_surname:
        errs.append("person-name answer must say 'first name' or 'surname' in clue")
    if strict_quality:
        bad_meta = _CLUE_META_BAN_RE.search(text)
        if bad_meta:
            errs.append(f"clue mentions forbidden meta word: {bad_meta.group(0).lower()}")
        if name_role == "first" and has_surname and not has_first:
            errs.append("clue says 'surname' but answer is the first name in the article")
        elif name_role == "surname" and has_first and not has_surname:
            errs.append("clue says 'first name' but answer is the surname in the article")
    if not _DATE_HINT_RE.search(text):
        for sw in STALE_WORDS:
            if re.search(rf"\b{sw}\b", low):
                errs.append(f"stale-sensitive word without date: {sw}")
                break
    return errs


def _validate_proposal_list(data: Any) -> list[dict[str, str]]:
    if isinstance(data, dict) and isinstance(data.get("candidates"), list):
        items = data["candidates"]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError("expected JSON list or {candidates: [...]}")
    out: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        ans = str(item.get("answer") or "").strip()
        aid = str(item.get("article_id") or "").strip()
        if ans and aid:
            out.append({"answer": ans, "article_id": aid})
    if not out:
        raise ValueError("proposal list is empty")
    return out


def _validate_clues_response(data: Any, expected_answers: Sequence[str]) -> dict[str, str]:
    if isinstance(data, dict) and isinstance(data.get("clues"), list):
        items = data["clues"]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError("expected JSON list or {clues: [...]}")
    found: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        ans = normalize_answer(str(item.get("answer") or ""))
        clue = normalize_clue_ascii(str(item.get("clue") or ""))
        if ans and clue:
            found[ans] = clue
    missing = [a for a in expected_answers if a not in found]
    if missing:
        raise ValueError(f"missing clues for: {', '.join(missing)}")
    return {a: found[a] for a in expected_answers}


def validate_judge_response(
    data: Any,
    expected_answers: Sequence[str],
    passages: dict[str, str] | None = None,
    allow_missing: bool = False,
) -> dict[str, JudgeResult]:
    if isinstance(data, dict) and isinstance(data.get("results"), list):
        items = data["results"]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError("expected JSON list or {results: [...]}")
    found: dict[str, JudgeResult] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        ans = normalize_answer(str(item.get("answer") or ""))
        if not isinstance(item.get("supported"), bool) or not isinstance(item.get("unique"), bool):
            raise ValueError(f"judge result for {ans} must have boolean supported and unique")
        evidence = normalize_clue_ascii(str(item.get("evidence") or ""))
        reason = normalize_clue_ascii(str(item.get("reason") or ""))
        if not ans:
            continue
        supported = item["supported"]
        unique = item["unique"]
        evidence_ok = True
        if supported and unique and passages is not None and ans in passages:
            norm_ev = _norm_for_verbatim(evidence)
            norm_pas = _norm_for_verbatim(passages[ans])
            if not norm_ev or norm_ev not in norm_pas:
                evidence_ok = False
                reason = f"Code gate rejected: evidence not verbatim in body passage ({reason})"
            elif not _whole_word_pattern(ans).search(norm_ev):
                evidence_ok = False
                reason = f"Code gate rejected: evidence does not contain answer {ans} ({reason})"
        found[ans] = JudgeResult(
            answer=ans,
            supported=supported,
            unique=unique,
            reason=reason,
            evidence=evidence,
            evidence_ok=evidence_ok,
        )
    missing = [a for a in expected_answers if a not in found]
    if missing:
        if not allow_missing:
            raise ValueError(f"missing judge results for: {', '.join(missing)}")
        for ans in missing:
            print(f"JUDGE_OMITTED_FAIL_CLOSED: {ans} (marked rejected after repair retry)")
            found[ans] = JudgeResult(
                answer=ans,
                supported=False,
                unique=False,
                reason="judge omitted word after repair",
                evidence="",
                evidence_ok=False,
            )
    return {a: found[a] for a in expected_answers}


def _model_extra_params(model: str) -> dict[str, Any] | None:
    if model.startswith("openai/gpt-oss-"):
        return {"reasoning_effort": "low"}
    return None


def _pace_after_live_call(res: llm.ChatResult, tpm_limit: int = 8000, min_sleep_s: float = 0.0) -> None:
    if res.cached:
        return
    # Spread calls smoothly so we stay below 8,000 TPM without unnecessary 429s.
    wait_s = max(min_sleep_s, (res.total_tokens / max(tpm_limit, 1)) * 60.0 + 1.0)
    time.sleep(wait_s)


def estimate_f3_day_cost(num_articles: int, batch_size: int = 10) -> dict[str, dict[str, int]]:
    batches = (num_articles + batch_size - 1) // batch_size
    proposal_tokens = batches * 2400
    clue_tokens = 2 * 2500
    judge_tokens = 3300
    return {
        "creator_cheap": {"calls": batches, "tokens": proposal_tokens},
        "creator": {"calls": 3, "tokens": clue_tokens + judge_tokens},
        "creator_reserve": {"calls": 2, "tokens": 5000},
    }


def propose_candidates(
    articles: Sequence[news.Article],
    news_date: str,
    client: llm.GroqClient,
    model: str,
    batch_size: int = 10,
    lead_words: int = 120,
    max_articles: int = 60,
    pace: bool = True,
) -> tuple[list[WordCandidate], dict[str, int], dict[str, int]]:
    """Propose candidate crossword answers (answers only, no clues) and verify in code."""
    # Balance topics when capping at max_articles.
    by_topic: dict[str, list[news.Article]] = {}
    for a in articles:
        if a.published_date == news_date:
            by_topic.setdefault(a.topic, []).append(a)
    selected: list[news.Article] = []
    max_len = max((len(v) for v in by_topic.values()), default=0)
    for i in range(max_len):
        for t in ("sports", "entertainment", "current_affairs", "other"):
            bucket = by_topic.get(t, [])
            if i < len(bucket) and len(selected) < max_articles:
                selected.append(bucket[i])

    raw_all: list[dict[str, str]] = []
    before_calls = client.stats.live_calls
    before_toks = client.stats.total_tokens

    for start in range(0, len(selected), batch_size):
        chunk = selected[start : start + batch_size]
        lines = []
        for a in chunk:
            lead = " ".join(a.text.split()[:lead_words])
            lines.append(f"- article_id: {a.article_id}\n  title: {a.title}\n  lead: {lead}")
        prompt = (
            "From each news item below, propose 2 distinct single-word crossword answers.\n"
            "Rules:\n"
            "- EXACTLY one English word or surname/proper noun, 3 to 9 letters, A-Z only (no spaces/hyphens/digits).\n"
            "- The word MUST appear verbatim as a whole word in the title or lead.\n"
            "- Prefer concrete nouns, names, places, teams, or strong verbs; avoid generic fillers.\n"
            "- For people, prefer surnames over first names.\n"
            'Return ONLY valid JSON: {"candidates": [{"answer": "WORD", "article_id": "..."}]}\n\n'
            "Articles:\n" + "\n".join(lines)
        )
        parsed, res = client.chat_json(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            validator=_validate_proposal_list,
            temperature=0.0,
            max_tokens=1800,
            extra_params=_model_extra_params(model),
        )
        raw_all.extend(parsed)
        if pace:
            _pace_after_live_call(res)

    pool, rejections = verify_proposals(raw_all, selected, news_date=news_date)
    usage = {
        "live_calls": client.stats.live_calls - before_calls,
        "total_tokens": client.stats.total_tokens - before_toks,
        "raw_proposals": len(raw_all),
        "articles_used": len(selected),
    }
    return pool, rejections, usage


def build_clue_prompt(
    chunk: Sequence[tuple[WordCandidate, str]],
    help_level: int = 0,
) -> str:
    """Build clue prompt; help_level=0 matches the exact v1 prompt string bit-for-bit."""
    if help_level == 0:
        items_text = "\n".join(
            f"- answer: {c.answer} | len: {len(c.answer)} | style: {style} | person_name: {'yes' if c.is_person_name else 'no'}\n  passage: {c.passage}"
            for c, style in chunk
        )
        return (
            "Write ONE concise crossword clue per answer below using ONLY the given body passage.\n"
            "Styles:\n"
            "- direct: clear factual reference to the passage wording.\n"
            "- indirect: describe it obliquely using one concrete fact from the passage.\n"
            "Hard rules:\n"
            "- 20 to 110 characters per clue, plain ASCII punctuation.\n"
            "- Do NOT include the answer letters consecutively anywhere in the clue (even inside another word!).\n"
            "- Do NOT write near-copies of the headline.\n"
            "- If person_name is yes (part of a person's name), your clue MUST plainly include 'first name' or 'surname' (no clever wordplay).\n"
            "- Do NOT add any descriptive detail, location, adjective, or cause that the passage does not explicitly state.\n"
            "- Copy every role, title, action, and number accurately from the passage (do not swap people or titles).\n"
            "- Avoid undated stale words: current, latest, new, now, today, yesterday, tomorrow.\n"
            'Return ONLY valid JSON: {"clues": [{"answer": "WORD", "clue": "..."}]}\n\n'
            + items_text
        )

    # Levels 1 and 2 always use direct style only and may use the headline for a named anchor.
    extra_lines = [
        "- Help level 1: INCLUDE a named person, team, place, or event from the passage or headline without revealing any answer, "
        "and NEVER remove the factual description of what the answer is.",
        "- If person_name is yes, you MUST keep the exact words 'first name' or 'surname' matching the person's full name in the passage.",
        "- NEVER use the words: now, latest, current, new, today, yesterday, tomorrow.",
    ]
    if help_level >= 2:
        extra_lines.append(
            "- Help level 2: ALSO include a plain everyday description of what the answer is (e.g. city, bowler, film, festival, minister)."
        )
    items_text = "\n".join(
        f"- answer: {c.answer} | len: {len(c.answer)} | style: direct | "
        f"person_name: {'yes' if c.is_person_name else 'no'}"
        f"{f' (role={c.name_role})' if c.name_role else ''} | headline: {c.source_title}\n  passage: {c.passage}"
        for c, _ in chunk
    )
    return (
        "Write ONE concise direct crossword clue per answer below using ONLY the given body passage and headline.\n"
        "Styles:\n"
        "- direct: clear factual reference to the passage wording.\n"
        "Help level rules:\n"
        + "\n".join(extra_lines)
        + "\nHard rules:\n"
        "- 20 to 110 characters per clue, plain ASCII punctuation.\n"
        "- Do NOT include the answer letters consecutively anywhere in the clue (even inside another word!).\n"
        "- Do NOT write near-copies of the headline.\n"
        "- If person_name is yes (part of a person's name), your clue MUST plainly include 'first name' or 'surname' (no clever wordplay).\n"
        "- Do NOT add any descriptive detail, location, adjective, or cause that the passage does not explicitly state.\n"
        "- Copy every role, title, action, and number accurately from the passage (do not swap people or titles).\n"
        "- Avoid undated stale words: current, latest, new, now, today, yesterday, tomorrow.\n"
        'Return ONLY valid JSON: {"clues": [{"answer": "WORD", "clue": "..."}]}\n\n'
        + items_text
    )


def generate_clues(
    requests_list: Sequence[tuple[WordCandidate, str]],
    client: llm.GroqClient,
    model: str,
    batch_size: int = 6,
    pace: bool = True,
    help_level: int = 0,
) -> dict[str, str]:
    """Generate clues only for requested words in their assigned style (direct|indirect)."""
    out: dict[str, str] = {}
    for start in range(0, len(requests_list), batch_size):
        chunk = requests_list[start : start + batch_size]
        expected = [c.answer for c, _ in chunk]
        prompt = build_clue_prompt(chunk, help_level=help_level)
        parsed, res = client.chat_json(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            validator=lambda d, exp=expected: _validate_clues_response(d, exp),
            temperature=0.0,
            max_tokens=1600,
            extra_params=_model_extra_params(model),
        )
        out.update(parsed)
        if pace:
            _pace_after_live_call(res)
    return out


def judge_clues(
    items: Sequence[tuple[WordCandidate, str]],
    client: llm.GroqClient,
    model: str,
    pace: bool = True,
) -> dict[str, JudgeResult]:
    """Batch-judge clues using only the body passage and require verbatim evidence."""
    if not items:
        return {}
    expected = [c.answer for c, _ in items]
    passages = {c.answer: c.passage for c, _ in items}
    body = "\n\n".join(
        f"[{i + 1}] answer: {c.answer}\nclue: {clue}\npassage: {c.passage}"
        for i, (c, clue) in enumerate(items)
    )
    prompt = (
        "You are a strict crossword grounding judge. Judge ONLY from each item's body passage.\n"
        "Rules:\n"
        "- evidence: copy ONE complete sentence verbatim from the passage with NO ellipses (...) that directly contains the answer and backs the clue (empty string if none).\n"
        "- supported: true iff EVERY role, title, action, person, number, descriptive detail, location, cause, and timeline claim in the clue is explicitly stated in that evidence sentence. "
        "REJECT if the clue adds ANY detail not in the passage (e.g. 'at the valley's southern end' when the passage only names the town; 'dropped after his interview' when the passage does not state he was dropped because of/after the interview), or if any role/title differs (e.g. Defence Minister != Defence chief).\n"
        "- unique: true iff the clue points clearly to the given answer and NOT another obvious word from the passage. "
        "If the answer is only part of a person's multi-word name, REJECT unless the clue plainly says 'first name' or 'surname'.\n"
        "- reason: one short sentence.\n"
        'Return ONLY valid JSON: {"results": [{"answer": "WORD", "supported": true, "unique": true, "evidence": "...", "reason": "..."}]}\n\n'
        + body
    )
    messages = [{"role": "user", "content": prompt}]
    extra = _model_extra_params(model)
    res1 = client.chat(
        model=model,
        messages=messages,
        temperature=0.0,
        max_tokens=2000,
        extra_params=extra,
    )
    first_err = ""
    try:
        parsed1 = json.loads(llm._strip_json_fences(res1.content))
        out = validate_judge_response(parsed1, expected, passages=passages, allow_missing=False)
        if pace:
            _pace_after_live_call(res1)
        return out
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        first_err = str(exc)

    if pace:
        _pace_after_live_call(res1)
    repair_messages = [
        *messages,
        {"role": "assistant", "content": res1.content},
        {
            "role": "user",
            "content": (
                f"Your previous output was invalid: {first_err}. "
                "Return the COMPLETE valid JSON matching the required schema with ALL required items "
                "(not only the missing ones), with no prose."
            ),
        },
    ]
    res2 = client.chat(
        model=model,
        messages=repair_messages,
        temperature=0.0,
        max_tokens=2000,
        extra_params=extra,
    )
    parsed2 = json.loads(llm._strip_json_fences(res2.content))
    out2 = validate_judge_response(parsed2, expected, passages=passages, allow_missing=True)
    if pace:
        _pace_after_live_call(res2)
    return out2


def build_verified_puzzle_layout(
    pool: Sequence[WordCandidate],
    choose_layout_fn: Callable[[list[grid.Layout]], tuple[grid.Layout, dict[str, str]]],
    clue_fn: Callable[[list[tuple[WordCandidate, str]]], dict[str, str]],
    judge_fn: Callable[[list[tuple[WordCandidate, str]]], dict[str, JudgeResult]],
    seed: int = 42,
    k: int = 15,
    topic_quotas: dict[str, int] | None = None,
    max_loops: int = 3,
    extra_loops: int = 3,
    initial_banned: set[str] | None = None,
    strict_quality: bool = False,
) -> VerifiedLayoutResult:
    """Ban-and-rebuild loop that NEVER ships a judge-rejected or unjudged word."""
    by_answer = {c.answer: c for c in pool}
    banned: set[str] = {w.upper() for w in (initial_banned or set())}
    if strict_quality:
        for c in pool:
            if c.answer in GENERIC_ANSWERS or c.answer in TITLE_WORDS:
                banned.add(c.answer)
    verified_clues: dict[str, tuple[str, str]] = {}  # answer -> (style, clue)
    judge_cache: dict[str, JudgeResult] = {}
    rejected_events: list[dict[str, str]] = []

    def try_only_verified_layout(loop_idx: int) -> VerifiedLayoutResult | None:
        if len(verified_clues) < 8:
            return None
        ver_pool = [
            by_answer[a].to_grid_candidate()
            for a in verified_clues
            if a in by_answer and a not in banned
        ]
        if len(ver_pool) < 8:
            return None
        lays = grid.build_layouts(
            ver_pool,
            k=k,
            seed=seed + loop_idx * 97,
            topic_quotas=topic_quotas,
            time_limit_s=3.0,
        )
        if not lays:
            lays = grid.build_layouts(
                ver_pool,
                k=k,
                seed=seed + loop_idx * 97,
                topic_quotas=None,
                time_limit_s=3.0,
            )
        if not lays:
            return None
        lay, _ = choose_layout_fn(lays)
        answers = [w.answer for w in lay.words]
        for a in answers:
            cand = by_answer[a]
            if check_clue(
                a,
                verified_clues[a][1],
                forbidden_answers=answers,
                is_person_name=cand.is_person_name,
                name_role=cand.name_role,
                strict_quality=strict_quality,
            ):
                return None
        return VerifiedLayoutResult(
            layout=lay,
            clues={a: verified_clues[a][1] for a in answers},
            styles={a: verified_clues[a][0] for a in answers},
            judge_results={a: judge_cache[a] for a in answers},
            loops_used=loop_idx,
            banned=sorted(banned),
            rejected_events=rejected_events,
        )

    total_limit = max_loops + extra_loops
    for loop_idx in range(1, total_limit + 1):
        # After the initial max_loops, first try building purely from passed words.
        if loop_idx == max_loops + 1:
            fallback = try_only_verified_layout(loop_idx - 1)
            if fallback is not None:
                return fallback

        grid_pool = [c.to_grid_candidate() for c in pool if c.answer not in banned]
        lays = grid.build_layouts(
            grid_pool,
            k=k,
            seed=seed + loop_idx * 31,
            banned=banned,
            preferred=set(verified_clues.keys()),
            topic_quotas=topic_quotas,
            time_limit_s=3.0,
        )
        if not lays and topic_quotas:
            lays = grid.build_layouts(
                grid_pool,
                k=k,
                seed=seed + loop_idx * 31,
                banned=banned,
                preferred=set(verified_clues.keys()),
                topic_quotas=None,
                time_limit_s=3.0,
            )
        if not lays:
            fallback = try_only_verified_layout(loop_idx)
            if fallback is not None:
                return fallback
            raise RuntimeError(f"no valid layout available after {loop_idx} loops (banned={len(banned)})")

        chosen, styles = choose_layout_fn(lays)
        layout_answers = [w.answer for w in chosen.words]
        need_clue: list[tuple[WordCandidate, str]] = []
        for w in chosen.words:
            st = styles.get(w.answer, "direct")
            prev = verified_clues.get(w.answer)
            cand = by_answer[w.answer]
            if prev is None or prev[0] != st:
                need_clue.append((cand, st))
            else:
                # Re-check cached verified clue against the new grid's other answers and person-name rule.
                re_errs = check_clue(
                    cand.answer,
                    prev[1],
                    forbidden_answers=layout_answers,
                    is_person_name=cand.is_person_name,
                    name_role=cand.name_role,
                    strict_quality=strict_quality,
                )
                if re_errs:
                    need_clue.append((cand, st))

        new_clues = clue_fn(need_clue) if need_clue else {}
        det_failed = False
        to_judge: list[tuple[WordCandidate, str]] = []
        for cand, st in need_clue:
            clue = new_clues.get(cand.answer, "")
            errs = check_clue(
                cand.answer,
                clue,
                forbidden_answers=layout_answers,
                is_person_name=cand.is_person_name,
                name_role=cand.name_role,
                strict_quality=strict_quality,
            )
            if errs:
                banned.add(cand.answer)
                verified_clues.pop(cand.answer, None)
                rejected_events.append(
                    {"loop": str(loop_idx), "answer": cand.answer, "stage": "clue_check", "reason": "; ".join(errs)}
                )
                det_failed = True
            else:
                to_judge.append((cand, clue))

        judge_failed = False
        if to_judge:
            jres = judge_fn(to_judge)
            for cand, clue in to_judge:
                jr = jres[cand.answer]
                judge_cache[cand.answer] = jr
                if jr.passed:
                    st = styles.get(cand.answer, "direct")
                    verified_clues[cand.answer] = (st, clue)
                else:
                    banned.add(cand.answer)
                    verified_clues.pop(cand.answer, None)
                    rejected_events.append(
                        {"loop": str(loop_idx), "answer": cand.answer, "stage": "judge", "reason": jr.reason}
                    )
                    judge_failed = True

        if not det_failed and not judge_failed:
            answers = [w.answer for w in chosen.words]
            if all(a in verified_clues and a in judge_cache and judge_cache[a].passed for a in answers):
                return VerifiedLayoutResult(
                    layout=chosen,
                    clues={a: verified_clues[a][1] for a in answers},
                    styles={a: verified_clues[a][0] for a in answers},
                    judge_results={a: judge_cache[a] for a in answers},
                    loops_used=loop_idx,
                    banned=sorted(banned),
                    rejected_events=rejected_events,
                )

    fallback = try_only_verified_layout(total_limit)
    if fallback is not None:
        return fallback
    raise RuntimeError(
        f"failed to produce an all-judge-verified layout after {total_limit} loops "
        f"(verified={len(verified_clues)}, banned={len(banned)})"
    )
