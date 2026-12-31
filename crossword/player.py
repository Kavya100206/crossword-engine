from __future__ import annotations

import hashlib
import inspect
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Callable, Sequence

from crossword import llm, model, news
from starter.check_puzzle import LIMIT

THETA_DEFAULT = 0.5
MAX_OUTPUT_TOKENS = 1100
DEFAULT_TOP_K = 2
DEFAULT_MAX_PASSAGE_WORDS = 65
DEFAULT_MAX_CALLS = 6

PERSONA_DESC: dict[str, str] = {
    "sports_fan": "You are a sports fan. You closely read cricket, football, and other sports news; you only skim headlines for other topics.",
    "entertainment_fan": "You are an entertainment fan. You closely read film, music, and celebrity news; you only skim headlines for other topics.",
    "current_affairs_fan": "You are a current affairs fan. You closely read politics, business, and tech news; you only skim headlines for other topics.",
}

BATCH_PROMPT_TEMPLATE = (
    "{persona_desc}\n"
    "Solve the crossword clues below using the provided news passages and your general knowledge.\n"
    "Rules:\n"
    "- For each word ID, output ONE uppercase A-Z guess of the EXACT required length (no spaces/punctuation) "
    "and a calibrated confidence between 0.0 and 1.0.\n"
    "- Respect any known crossing letters in the pattern ('_' means unknown).\n"
    'Return ONLY valid JSON: {{"guesses": [{{"word": "1A", "guess": "WORD", "confidence": 0.7}}]}}\n\n'
    "Clues:\n{items}"
)


@dataclass(frozen=True)
class CorpusDoc:
    doc_id: str
    topic: str
    title: str
    text: str
    full_text: bool


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def build_corpus(articles: Sequence[news.Article], persona: str) -> list[CorpusDoc]:
    """Full text ONLY for persona's own topic; title only for all other topics including 'other'."""
    own_topic = model.PERSONA_TOPIC[persona]
    docs: list[CorpusDoc] = []
    for art in articles:
        if art.topic == own_topic:
            docs.append(
                CorpusDoc(
                    doc_id=art.article_id,
                    topic=art.topic,
                    title=art.title,
                    text=f"{art.title}. {art.text}",
                    full_text=True,
                )
            )
        else:
            docs.append(
                CorpusDoc(
                    doc_id=art.article_id,
                    topic=art.topic,
                    title=art.title,
                    text=art.title,
                    full_text=False,
                )
            )
    return docs


class BM25Index:
    """Lightweight stdlib BM25 retriever over corpus passages."""

    def __init__(self, docs: Sequence[CorpusDoc], max_passage_words: int = DEFAULT_MAX_PASSAGE_WORDS) -> None:
        self.max_passage_words = max_passage_words
        self.passages: list[tuple[str, str]] = []  # (doc_id, text)
        self.doc_tokens: list[list[str]] = []
        df: Counter[str] = Counter()
        for doc in docs:
            words = doc.text.split()
            if not doc.full_text or len(words) <= max_passage_words:
                chunk = " ".join(words[:max_passage_words])
                toks = _tokenize(chunk)
                self.passages.append((doc.doc_id, chunk))
                self.doc_tokens.append(toks)
                for t in set(toks):
                    df[t] += 1
            else:
                step = max(1, max_passage_words - 15)
                for start in range(0, len(words), step):
                    chunk = " ".join(words[start : start + max_passage_words])
                    if not chunk:
                        break
                    toks = _tokenize(chunk)
                    self.passages.append((doc.doc_id, chunk))
                    self.doc_tokens.append(toks)
                    for t in set(toks):
                        df[t] += 1
        self.n_docs = len(self.doc_tokens)
        self.avgdl = (sum(len(t) for t in self.doc_tokens) / self.n_docs) if self.n_docs else 1.0
        self.df = df
        self.tfs = [Counter(t) for t in self.doc_tokens]

    def retrieve(self, query: str, top_k: int = DEFAULT_TOP_K) -> list[str]:
        if not self.n_docs or top_k <= 0:
            return []
        q_toks = _tokenize(query)
        k1, b = 1.5, 0.75
        scores: list[tuple[float, int]] = []
        for idx in range(self.n_docs):
            tf = self.tfs[idx]
            dl = len(self.doc_tokens[idx]) or 1
            score = 0.0
            for term in q_toks:
                freq = tf.get(term, 0)
                if not freq:
                    continue
                df = self.df.get(term, 0)
                idf = math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))
                denom = freq + k1 * (1.0 - b + b * dl / self.avgdl)
                score += idf * (freq * (k1 + 1.0)) / denom
            if score > 0:
                scores.append((score, idx))
        scores.sort(key=lambda pair: -pair[0])
        # Keep distinct snippets; cap word count strictly.
        out: list[str] = []
        seen: set[str] = set()
        for _, idx in scores:
            text = self.passages[idx][1]
            if text in seen:
                continue
            seen.add(text)
            out.append(" ".join(text.split()[: self.max_passage_words]))
            if len(out) >= top_k:
                break
        return out


def _word_cells(word: dict[str, Any]) -> list[tuple[int, int]]:
    dr, dc = (0, 1) if word["direction"] == "across" else (1, 0)
    r0, c0 = int(word["row"]) - 1, int(word["col"]) - 1
    return [(r0 + i * dr, c0 + i * dc) for i in range(int(word["length"]))]


def _pattern_for(word: dict[str, Any], known_cells: dict[tuple[int, int], str]) -> str:
    return "".join(known_cells.get(pos, "_") for pos in _word_cells(word))


def _matches_pattern(guess: str, pattern: str) -> bool:
    if len(guess) != len(pattern):
        return False
    return all(p == "_" or g == p for g, p in zip(guess, pattern))


def _sanitize_guess(raw_guess: str, length: int) -> str:
    cleaned = raw_guess.strip().upper()
    if len(cleaned) != length or not re.fullmatch(r"[A-Z]+", cleaned):
        return ""
    return cleaned


def _validate_batch_response(data: Any, expected_ids: Sequence[str]) -> dict[str, tuple[str, float]]:
    if isinstance(data, dict) and isinstance(data.get("guesses"), list):
        items = data["guesses"]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError("expected JSON {guesses: [...]}")
    found: dict[str, tuple[str, float]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        wid = str(item.get("word") or "").strip().upper()
        if not wid:
            continue
        guess = str(item.get("guess") or "")
        try:
            conf = float(item.get("confidence", 0.0))
        except (TypeError, ValueError):
            conf = 0.0
        conf = max(0.0, min(1.0, conf))
        found[wid] = (guess, conf)
    missing = [w for w in expected_ids if w not in found]
    if missing:
        raise ValueError(f"missing guesses for: {', '.join(missing)}")
    return {w: found[w] for w in expected_ids}


def _trim_prompt_to_budget(
    persona: str,
    words: Sequence[dict[str, Any]],
    patterns: dict[str, str],
    passages_by_word: dict[str, list[str]],
    max_prompt_chars: int = 18000,
) -> str:
    """Assemble batched player prompt guaranteed to fit comfortably under 8,000 TPM."""
    def render(snippet_limit: int) -> str:
        blocks = []
        for w in words:
            wid = w["id"]
            snips = passages_by_word.get(wid, [])
            trimmed = [" ".join(s.split()[:snippet_limit]) for s in snips if s]
            ctx = " | ".join(trimmed) if trimmed else "(no matching passage)"
            blocks.append(f"- {wid} ({w['length']} letters, pattern {patterns[wid]}): {w['clue']}\n  ctx: {ctx}")
        return BATCH_PROMPT_TEMPLATE.format(
            persona_desc=PERSONA_DESC[persona],
            items="\n".join(blocks),
        )

    for limit in (DEFAULT_MAX_PASSAGE_WORDS, 45, 30, 18, 0):
        prompt = render(limit)
        if len(prompt) <= max_prompt_chars:
            return prompt
    return render(0)


def play_puzzle(
    puzzle_pub: dict[str, Any],
    persona: str,
    corpus: Sequence[CorpusDoc],
    client: llm.GroqClient,
    model: str,
    answer_checker: Callable[[str, str], bool],
    theta: float = THETA_DEFAULT,
    top_k: int = DEFAULT_TOP_K,
    max_passage_words: int = DEFAULT_MAX_PASSAGE_WORDS,
    max_calls: int = DEFAULT_MAX_CALLS,
) -> dict[str, Any]:
    """Fixed, blind, memoryless batched player for one persona."""
    words: list[dict[str, Any]] = list(puzzle_pub["words"])
    by_id = {w["id"]: w for w in words}
    limit = LIMIT[persona]
    index = BM25Index(corpus, max_passage_words=max_passage_words)
    passages_by_word = {w["id"]: index.retrieve(w["clue"], top_k=top_k) for w in words}

    known_cells: dict[tuple[int, int], str] = {}
    unsolved: set[str] = {w["id"] for w in words}
    predictions: dict[str, tuple[str, float]] = {}  # wid -> (sanitized_guess, conf)
    last_queried_pattern: dict[str, str] = {}
    calls_used = 0
    before_live = client.stats.live_calls
    before_toks = client.stats.total_tokens

    def query_batch(word_ids: list[str]) -> None:
        nonlocal calls_used
        if not word_ids or calls_used >= max_calls:
            return
        subset = [by_id[wid] for wid in word_ids]
        patterns = {wid: _pattern_for(by_id[wid], known_cells) for wid in word_ids}
        prompt = _trim_prompt_to_budget(persona, subset, patterns, passages_by_word)
        extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss-") else None
        parsed, _ = client.chat_json(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            validator=lambda d, exp=word_ids: _validate_batch_response(d, exp),
            temperature=0.0,
            max_tokens=MAX_OUTPUT_TOKENS,
            extra_params=extra,
        )
        calls_used += 1
        for wid in word_ids:
            raw_g, conf = parsed[wid]
            predictions[wid] = (_sanitize_guess(raw_g, int(by_id[wid]["length"])), conf)
            last_queried_pattern[wid] = patterns[wid]

    # Initial single batched call for all open words.
    query_batch([w["id"] for w in words])

    attempts: list[dict[str, str]] = []
    trace: list[dict[str, Any]] = []
    solved: set[str] = set()
    streak = 0

    while unsolved and streak < limit:
        # Ensure any unsolved word whose crossings changed is re-queried before submitting.
        changed_now = [
            wid
            for wid in sorted(unsolved)
            if _pattern_for(by_id[wid], known_cells) != last_queried_pattern.get(wid, "")
        ]
        if changed_now and calls_used < max_calls:
            query_batch(changed_now)

        # Highest confidence unsolved word next (stable tie-break by word id).
        next_wid = max(sorted(unsolved), key=lambda wid: predictions.get(wid, ("", 0.0))[1])
        raw_guess, conf = predictions.get(next_wid, ("", 0.0))
        current_pattern = _pattern_for(by_id[next_wid], known_cells)
        fits_pattern = bool(raw_guess) and _matches_pattern(raw_guess, current_pattern)
        submitted = raw_guess if (conf >= theta and fits_pattern) else ""
        is_correct = bool(submitted) and answer_checker(next_wid, submitted)

        attempts.append({"word": next_wid, "guess": submitted})
        trace.append(
            {
                "word": next_wid,
                "raw_guess": raw_guess,
                "pattern": current_pattern,
                "submitted": submitted,
                "confidence": conf,
                "pattern_ok": fits_pattern,
                "correct": is_correct,
            }
        )
        unsolved.remove(next_wid)

        if is_correct:
            solved.add(next_wid)
            streak = 0
            # Fill crossing letters revealed by this verified correct guess.
            for (r, c), ch in zip(_word_cells(by_id[next_wid]), submitted):
                known_cells[(r, c)] = ch
        else:
            streak += 1

    play_entry = {
        "persona": persona,
        "attempts": attempts,
        "gave_up": streak >= limit,
        "words_solved": len(solved),
    }
    return {
        "play": play_entry,
        "trace": trace,
        "calls_used": calls_used,
        "live_calls": client.stats.live_calls - before_live,
        "tokens": client.stats.total_tokens - before_toks,
    }


def compute_fingerprint(
    model: str,
    theta: float = THETA_DEFAULT,
    top_k: int = DEFAULT_TOP_K,
    max_passage_words: int = DEFAULT_MAX_PASSAGE_WORDS,
    max_calls: int = DEFAULT_MAX_CALLS,
) -> str:
    src = inspect.getsource(build_corpus) + inspect.getsource(BM25Index) + inspect.getsource(play_puzzle)
    payload = {
        "model": model,
        "theta": theta,
        "top_k": top_k,
        "max_passage_words": max_passage_words,
        "max_calls": max_calls,
        "prompt_template": BATCH_PROMPT_TEMPLATE,
        "persona_desc": PERSONA_DESC,
        "source_sha256": hashlib.sha256(src.encode("utf-8")).hexdigest(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
