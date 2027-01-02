from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from crossword import candidates, cli, config, grid, llm, loop, news, v3
from starter.check_puzzle import check as check_puzzle


def _make_cand(
    answer: str,
    topic: str = "sports",
    headline: str = "India beat Australia in Melbourne thriller",
    passage: str | None = None,
    url: str | None = None,
    day: str = "2026-12-25",
    is_person_name: bool = False,
    name_role: str = "",
) -> candidates.WordCandidate:
    u = url or f"https://example.com/{day}/{answer.lower()}"
    p = passage or f"The report describes {answer.title()} during the big match in Melbourne."
    return candidates.WordCandidate(
        answer=answer,
        topic=topic,
        article_id=f"art-{answer.lower()}",
        source_title=headline,
        source_url=u,
        published_date=day,
        tier="H" if answer.lower() in headline.lower() else "B",
        article_len=320,
        freq_in_day=1,
        passage=p,
        is_person_name=is_person_name,
        name_keys=(f"person:{answer}_TEST",) if is_person_name else (),
        name_role=name_role,
    )


def _make_pool(day: str = "2026-12-25") -> list[candidates.WordCandidate]:
    # 21 interlocking friendly words across 3 topics so 9x9 grids with 3/3/2 quotas succeed reliably.
    sports = ["BUMRAH", "ROHIT", "GILL", "KOHLI", "SHAMI", "PANT", "SIRAJ"]
    ent = ["SHAH", "RUKH", "KHAN", "KAPOOR", "SINGH", "RAO", "MENON"]
    ca = ["MODI", "DELHI", "MUMBAI", "PUNE", "ASSAM", "KERALA", "GOA"]
    out: list[candidates.WordCandidate] = []
    for topic, words in (("sports", sports), ("entertainment", ent), ("current_affairs", ca)):
        for w in words:
            out.append(
                _make_cand(
                    answer=w,
                    topic=topic,
                    headline=f"Alpha Bravo Charlie Delta Echo Foxtrot {w.title()} headline",
                    passage=f"A body sentence mentions {w.title()} cleanly in context.",
                    day=day,
                )
            )
    return out


def _make_articles(day: str, pool: list[candidates.WordCandidate]) -> list[news.Article]:
    body = " ".join(["word"] * 260)
    return [
        news.Article(
            article_id=c.article_id,
            title=c.source_title,
            url=c.source_url,
            source="test",
            published_at_utc=f"{day}T13:30:00Z",
            published_date=day,
            topic=c.topic,
            text=f"{c.passage} {body}",
            word_count=270,
            provider="test",
        )
        for c in pool
    ]


def _make_clue_for_anchor(cand: candidates.WordCandidate, target_anchor: str) -> str:
    topic_lbl = "national" if cand.topic == "current_affairs" else cand.topic
    if target_anchor == "high":
        # Exactly 2 shared content words with headline ("Alpha", "Bravo"), never >3 consecutive.
        return f"Alpha clue about Bravo figure in {topic_lbl} news item"
    # 0 shared content words with headline.
    return f"Zebra figure featured in {topic_lbl} story item"


class FakeV3LLMClient:
    """Offline fake GroqClient returning valid v3 clues, judge passes, and deterministic player guesses."""

    def __init__(
        self,
        fail_on_day: str | None = None,
        fail_at_call: int | None = None,
        solve_by_default: bool = True,
    ) -> None:
        self.fail_on_day = fail_on_day
        self.fail_at_call = fail_at_call
        self.solve_by_default = solve_by_default
        self.stats = llm.LLMStats()
        self.calls: list[dict[str, Any]] = []
        self._answers_by_clue: dict[str, str] = {}
        self._ev_by_ans: dict[str, str] = {}

    def chat(self, model: str, messages: list[dict[str, str]], **kwargs: Any) -> llm.ChatResult:
        _, res = self.chat_json(model=model, messages=messages, validator=lambda d: d, **kwargs)
        return res

    def chat_json(self, model: str, messages: list[dict[str, str]], validator: Any, **kwargs: Any) -> tuple[Any, llm.ChatResult]:
        prompt = messages[0]["content"]
        self.calls.append({"model": model, "prompt_head": prompt[:80]})
        self.stats.live_calls += 1
        self.stats.total_tokens += 100
        if self.fail_at_call is not None and self.stats.live_calls >= self.fail_at_call:
            raise RuntimeError(f"forced failure at call {self.stats.live_calls}")

        if "Write ONE natural, concise crossword clue" in prompt:
            clues = []
            # Parse blocks from build_v3_clue_prompt (includes required/avoid headline words line).
            for m in re.finditer(
                r"- answer: ([A-Z]+) \| len: \d+ \| target_anchor: (low|high).*?\n  headline: ([^\n]+)\n(?:  [^\n]+\n)?  passage: ([^\n]+)",
                prompt,
            ):
                ans, target, headline, passage = m.group(1), m.group(2), m.group(3), m.group(4)
                if self.fail_on_day and self.fail_on_day in headline:
                    raise RuntimeError(f"forced failure on {self.fail_on_day}")
                if target == "high":
                    clue = f"Alpha item with Bravo detail on major {ans[0].lower()} event"
                else:
                    clue = f"Zebra item with Quartz detail on major {ans[0].lower()} event"
                # Ensure clue never contains the answer substring (e.g., 3-letter words like RAO/GOA).
                if ans.lower() in re.sub(r"[^a-z]", "", clue.lower()):
                    clue = f"{'Alpha Bravo ' if target == 'high' else 'Zebra Quartz '}clue for fixture item"
                clues.append({"answer": ans, "clue": clue})
                self._answers_by_clue[clue] = ans
                self._ev_by_ans[ans] = passage.split(".")[0].strip() + "."
            data = {"clues": clues}
            return validator(data), llm.ChatResult(content=json.dumps(data), model=model, cached=False, prompt_tokens=60, completion_tokens=40, total_tokens=100)

        if "judge" in prompt.lower() or "supported" in prompt.lower():
            # Judge prompt lists JSON/blocks containing answer + clue + passage.
            # Extract (answer, passage) pairs from candidates.judge_clues format.
            judgments = []
            for m in re.finditer(r"answer:\s*([A-Z]+).*?passage:\s*([^\n]+)", prompt, flags=re.S):
                ans = m.group(1)
                ev = self._ev_by_ans.get(ans) or m.group(2).strip().split(".")[0] + "."
                judgments.append({"answer": ans, "supported": True, "unique": True, "evidence": ev, "reason": "ok"})
            if not judgments:
                for m in re.finditer(r'"answer":\s*"([A-Z]+)"', prompt):
                    ans = m.group(1)
                    judgments.append({"answer": ans, "supported": True, "unique": True, "evidence": self._ev_by_ans.get(ans, ""), "reason": "ok"})
            data = {"results": judgments}
            return validator(data), llm.ChatResult(content=json.dumps(data), model=model, cached=False, prompt_tokens=60, completion_tokens=40, total_tokens=100)

        # Player batched prompt: parse "- {wid} ({length} letters, pattern {pat}): {clue}" lines.
        guesses = []
        for m in re.finditer(r"^- ([0-9]+[AD]) \((\d+) letters, pattern ([A-Z_]+)\): ([^\n]+)", prompt, flags=re.M):
            wid, wlen_s, pat, clue_txt = m.group(1), m.group(2), m.group(3), m.group(4).strip()
            wlen = int(wlen_s)
            guess = self._answers_by_clue.get(clue_txt, "") if self.solve_by_default else ""
            if len(guess) != wlen or any(p != "_" and p != g for p, g in zip(pat, guess)):
                guess = ""
            guesses.append({"word": wid, "guess": guess, "confidence": 0.9 if guess else 0.1})
        data = {"guesses": guesses}
        return validator(data), llm.ChatResult(content=json.dumps(data), model=model, cached=False, prompt_tokens=60, completion_tokens=40, total_tokens=100)


def test_anchor_count_and_consecutive_words() -> None:
    headline = "India beats Australia in Melbourne Boxing Day Test match"
    # Answer INDIA is excluded; beats/melbourne/boxing are content words (day is stopword).
    cnt_low, shared_low = v3.anchor_info("Famous cricket venue abroad", headline, "INDIA")
    assert cnt_low == 0 and shared_low == []
    assert v3.classify_anchor(cnt_low) == "low"

    cnt_high, shared_high = v3.anchor_info("India clue citing Melbourne Boxing win", headline, "INDIA")
    assert cnt_high == 2 and shared_high == ["boxing", "melbourne"]
    assert v3.classify_anchor(cnt_high) == "high"

    assert v3.classify_anchor(4) == "too_high"
    assert v3.max_consecutive_headline_words("Match at Melbourne Boxing Day venue", headline) == 3
    assert v3.max_consecutive_headline_words("Melbourne Boxing Day Test drama", headline) == 4


def test_check_v3_clue_enforces_all_phase3_rules() -> None:
    # Generic answer and title word rejected even when called directly.
    g_cand = _make_cand("SPORTS", headline="Big weekend event")
    g_errs, _ = v3.check_v3_clue(g_cand, "Athletic fixture watched by fans everywhere", ["SPORTS"])
    assert any("generic" in e for e in g_errs)

    t_cand = _make_cand("SHEIKH", headline="Leader addresses summit")
    t_errs, _ = v3.check_v3_clue(t_cand, "Honorific used before a politician in news", ["SHEIKH"])
    assert any("title word" in e for e in t_errs)

    # Meta words banned.
    c = _make_cand("KOHLI", headline="Alpha Bravo Charlie Delta Echo Foxtrot")
    m_errs, _ = v3.check_v3_clue(c, "Cricketer mentioned in this passage today", ["KOHLI"])
    assert any("meta word" in e for e in m_errs)

    # Wrong first name / surname label rejected.
    fn_cand = _make_cand("JANHVI", headline="Star promotes movie", is_person_name=True, name_role="first")
    fn_errs, _ = v3.check_v3_clue(fn_cand, "Actor's surname promoted in film update", ["JANHVI"])
    assert any("first name" in e for e in fn_errs)

    # 4+ anchor words rejected.
    c4 = _make_cand("KOHLI", headline="Alpha Bravo Charlie Delta Echo Foxtrot")
    e4, ac4 = v3.check_v3_clue(c4, "Alpha star near Bravo Charlie Delta site", ["KOHLI"])
    assert ac4 == 4 and any(">=4" in e for e in e4)

    # >3 consecutive words from headline rejected.
    ec, _ = v3.check_v3_clue(c4, "Story citing Alpha Bravo Charlie Delta here", ["KOHLI"])
    assert any("consecutive" in e for e in ec)

    # Anchor target mismatch rejected.
    em, acm = v3.check_v3_clue(c4, "Zebra star playing abroad in winter", ["KOHLI"], target_anchor="high")
    assert acm == 0 and any("anchor mismatch" in e for e in em)


def test_anchor_model_neutral_prior_and_censoring() -> None:
    am = v3.default_anchor_model()
    assert set(am.cells.keys()) == set(v3.ANCHOR_CELLS)
    for k in v3.ANCHOR_CELLS:
        assert am.cells[k].alpha == 2.0 and am.cells[k].beta == 2.0
        assert abs(am.cells[k].mean - 0.5) < 1e-9

    puzzle = {
        "words": [
            {"id": "1A", "answer": "ROHIT", "topic": "sports"},
            {"id": "2A", "answer": "DELHI", "topic": "current_affairs"},
        ],
        "plays": [
            {
                "persona": "sports_fan",
                "words_solved": 1,
                "attempts": [{"word": "1A", "guess": "ROHIT"}],
            }
        ],
    }
    updated, upd = v3.update_anchor_model(
        am,
        puzzle,
        word_anchors={"ROHIT": "high", "DELHI": "low"},
        requested_mix={"low": 1, "high": 1},
        actual_mix={"low": 1, "high": 1},
    )
    assert upd["censored_count"] == 1
    assert updated.cells["own|high"].alpha == 3.0 and updated.cells["own|high"].beta == 2.0
    assert updated.cells["other|low"].alpha == 2.0 and updated.cells["other|low"].beta == 2.0
    assert "own|high" in upd["plain_reason"]
    assert "requested=" in upd["plain_reason"] and "actual=" in upd["plain_reason"]


def test_choose_layout_enforces_min_two_low_and_two_high() -> None:
    pool = _make_pool()
    by_ans = {c.answer: c for c in pool}
    lays = grid.build_layouts([c.to_grid_candidate() for c in pool], k=5, seed=42, topic_quotas=v3.TOPIC_QUOTAS)
    assert lays
    am = v3.default_anchor_model()
    _, anchors, _ = v3.choose_layout_and_anchors(lays, by_ans, am, seed=42)
    n_low = sum(1 for v in anchors.values() if v == "low")
    n_high = sum(1 for v in anchors.values() if v == "high")
    assert n_low >= 2 and n_high >= 2


def test_default_model_chooses_balanced_four_four() -> None:
    pool = _make_pool()
    by_ans = {c.answer: c for c in pool}
    lays = grid.build_layouts([c.to_grid_candidate() for c in pool], k=5, seed=42, topic_quotas=v3.TOPIC_QUOTAS)
    assert lays
    am = v3.default_anchor_model()
    for seed in (1, 17, 42, 101):
        _, anchors, _ = v3.choose_layout_and_anchors(lays, by_ans, am, seed=seed)
        n_low = sum(1 for v in anchors.values() if v == "low")
        n_high = sum(1 for v in anchors.values() if v == "high")
        assert (n_low, n_high) == (4, 4)


def test_retry_once_then_swap_on_anchor_miss() -> None:
    pool = _make_pool()
    am = v3.default_anchor_model()
    attempts: dict[str, int] = {}
    stubborn = {"BUMRAH", "ROHIT"}

    def clue_fn(reqs: list[tuple[candidates.WordCandidate, str, str]]) -> dict[str, str]:
        out: dict[str, str] = {}
        for cand, want, _ in reqs:
            attempts[cand.answer] = attempts.get(cand.answer, 0) + 1
            if cand.answer in stubborn:
                # Deliberately return wrong anchor level (0 shared when high, 2 shared when low).
                wrong = "low" if want == "high" else "high"
                out[cand.answer] = _make_clue_for_anchor(cand, wrong)
            else:
                out[cand.answer] = _make_clue_for_anchor(cand, want)
        return out

    def judge_fn(items: list[tuple[candidates.WordCandidate, str]]) -> dict[str, candidates.JudgeResult]:
        return {
            c.answer: candidates.JudgeResult(answer=c.answer, supported=True, unique=True, reason="ok", evidence=c.passage, evidence_ok=True)
            for c, _ in items
        }

    res = v3.build_verified_v3_layout(
        pool=pool, am=am, clue_fn=clue_fn, judge_fn=judge_fn, seed=11, enforce_anchor_target=True
    )
    assert len(res.layout.words) == 8
    assert all(res.judge_results[w.answer].passed for w in res.layout.words)
    # Any stubborn word that was selected must have been retried once (2 attempts) and swapped out.
    for w in stubborn:
        if attempts.get(w, 0) > 0:
            assert attempts[w] == 2
            assert w not in res.clues


def test_anchor_miss_does_not_retry_or_swap_by_default() -> None:
    pool = _make_pool()
    am = v3.default_anchor_model()
    calls_by_word: dict[str, int] = {}

    def clue_fn(reqs: list[tuple[candidates.WordCandidate, str, str]]) -> dict[str, str]:
        out: dict[str, str] = {}
        for cand, want, _ in reqs:
            calls_by_word[cand.answer] = calls_by_word.get(cand.answer, 0) + 1
            # Deliberately return the opposite anchor level every time.
            wrong = "low" if want == "high" else "high"
            out[cand.answer] = _make_clue_for_anchor(cand, wrong)
        return out

    def judge_fn(items: list[tuple[candidates.WordCandidate, str]]) -> dict[str, candidates.JudgeResult]:
        return {
            c.answer: candidates.JudgeResult(answer=c.answer, supported=True, unique=True, reason="ok", evidence=c.passage, evidence_ok=True)
            for c, _ in items
        }

    res = v3.build_verified_v3_layout(pool=pool, am=am, clue_fn=clue_fn, judge_fn=judge_fn, seed=42)
    assert res.loops_used == 1
    assert res.swaps == 0
    assert all(v == 1 for v in calls_by_word.values())
    assert res.requested_anchors != res.actual_anchors


def test_pick_headline_anchor_words_and_prompt() -> None:
    cand = _make_cand(
        "KOHLI",
        headline="India beats Australia in Melbourne Boxing Day Test",
        passage="Star batter Kohli led India to a thrilling Melbourne victory over Australia.",
    )
    picked = v3.pick_headline_anchor_words(cand, k=2)
    assert len(picked) == 2
    assert all(w.lower() != "kohli" for w in picked)
    assert "Melbourne" in picked and "Australia" in picked

    # Never picks any other answer in the current grid.
    picked_f = v3.pick_headline_anchor_words(cand, k=2, forbidden_answers=["KOHLI", "MELBOURNE", "AUSTRALIA"])
    assert all(w.lower() not in {"kohli", "melbourne", "australia"} for w in picked_f)

    # Skips vague words like pleasant, morning, across, millions; prefers names over common words.
    vague_cand = _make_cand(
        "MODI",
        headline="Pleasant morning across millions greets Modi in Varanasi",
        passage="Crowds in Varanasi welcomed Modi during a pleasant morning across millions.",
    )
    picked_v = v3.pick_headline_anchor_words(vague_cand, k=2)
    assert picked_v[0] == "Varanasi"
    for bad in ("pleasant", "morning", "across", "millions", "modi"):
        assert bad not in [w.lower() for w in picked_v]

    # When only 1 good word exists, prompt does not demand 2.
    one_cand = _make_cand(
        "MODI",
        headline="Pleasant morning across millions for Modi in Varanasi",
        passage="Crowds in Varanasi welcomed Modi during a pleasant morning across millions.",
    )
    one_prompt = v3.build_v3_clue_prompt([(one_cand, "high", "")])
    assert "include if natural" in one_prompt and "Varanasi" in one_prompt

    # When 0 good words exist, returns [] and builds a valid prompt.
    none_cand = _make_cand(
        "MODI",
        headline="Pleasant morning across millions for Modi",
        passage="A pleasant morning across millions for Modi.",
    )
    assert v3.pick_headline_anchor_words(none_cand, k=2) == []
    none_prompt = v3.build_v3_clue_prompt([(none_cand, "high", "")])
    assert "none available" in none_prompt

    hi_prompt = v3.build_v3_clue_prompt([(cand, "high", "")])
    assert "required_headline_words" in hi_prompt
    for w in picked:
        assert w in hi_prompt

    lo_prompt = v3.build_v3_clue_prompt([(cand, "low", "")])
    assert "avoid_headline_words" in lo_prompt


def test_v3_offline_allows_one_low_while_live_keeps_two() -> None:
    pool = _make_pool()
    by_ans = {c.answer: c for c in pool}
    lays = grid.build_layouts([c.to_grid_candidate() for c in pool], k=5, seed=42, topic_quotas=v3.TOPIC_QUOTAS)
    assert lays

    # Strongly favor high-anchor clues (0.75 vs 0.25) so optimal target 5.5 prefers 7 high / 1 low.
    live_am = v3.AnchorModel(
        cells={
            "own|low": v3.model.BetaCell(25, 75),
            "own|high": v3.model.BetaCell(75, 25),
            "other|low": v3.model.BetaCell(25, 75),
            "other|high": v3.model.BetaCell(75, 25),
        },
        min_low=2,
    )
    _, live_anchors, _ = v3.choose_layout_and_anchors(lays, by_ans, live_am, seed=42)
    assert sum(1 for v in live_anchors.values() if v == "low") >= 2

    offline_am = live_am.copy()
    offline_am.min_low = 1
    _, off_anchors, _ = v3.choose_layout_and_anchors(lays, by_ans, offline_am, seed=42)
    assert sum(1 for v in off_anchors.values() if v == "low") == 1
    assert sum(1 for v in off_anchors.values() if v == "high") == 7


def test_build_v3_offline_dedupes_and_uses_beta_2_2(tmp_path: Path) -> None:
    d1 = tmp_path / "base"
    d2 = tmp_path / "dev"
    d1.mkdir()
    d2.mkdir()
    puzzle = {
        "news_date": "2026-12-25",
        "words": [
            {
                "id": "1A",
                "answer": "ROHIT",
                "topic": "sports",
                "clue": "Alpha Bravo captain hit fifty",
                "source": {"title": "Alpha Bravo Charlie headline"},
            },
            {
                "id": "2A",
                "answer": "DELHI",
                "topic": "current_affairs",
                "clue": "Zebra capital winter fog report",
                "source": {"title": "Alpha Bravo Charlie headline"},
            },
        ],
        "plays": [
            {
                "persona": "sports_fan",
                "attempts": [
                    {"word": "1A", "guess": "ROHIT"},
                    {"word": "2A", "guess": "WRONG"},
                ],
            }
        ],
    }
    # Write the exact same puzzle into both directories to verify deduplication.
    (d1 / "round_1.json").write_text(json.dumps(puzzle), encoding="utf-8")
    (d2 / "round_1.json").write_text(json.dumps(puzzle), encoding="utf-8")

    out_dir = tmp_path / "v3_offline"
    summary = v3.build_v3_offline_state(log_dirs=(d1, d2), out_dir=out_dir)
    assert summary["raw_attempts"] == 4
    assert summary["deduped_attempts"] == 2
    assert summary["duplicates_removed"] == 2
    assert (out_dir / "anchor_model.json").exists()
    assert (out_dir / "build_summary.json").exists()

    am = v3.AnchorModel.load(out_dir)
    assert am.cells["own|high"].alpha == 3.0 and am.cells["own|high"].beta == 2.0
    assert am.cells["other|low"].alpha == 2.0 and am.cells["other|low"].beta == 3.0
    assert am.cells["own|low"].alpha == 2.0 and am.cells["own|low"].beta == 2.0
    assert am.cells["other|high"].alpha == 2.0 and am.cells["other|high"].beta == 2.0


def test_run_final_cli_days_and_state_dir() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(
        ["run-final", "--state-dir", "creator_state/v3_offline", "--days", "2026-12-31", "2027-01-01", "2027-01-02"]
    )
    assert args.state_dir == Path("creator_state/v3_offline")
    assert args.days == ["2026-12-31", "2027-01-01", "2027-01-02"]


def test_full_five_round_v3_fake_run(tmp_path: Path) -> None:
    cfg = config.load_config()
    days = list(cfg.dates.dev_days)
    articles_dir = tmp_path / "articles"
    pools_dir = tmp_path / "pools"
    articles_dir.mkdir()
    pools_dir.mkdir()
    for d in days:
        pool = _make_pool(day=d)
        arts = _make_articles(d, pool)
        (pools_dir / f"{d}.json").write_text(json.dumps([c.to_dict() for c in pool]), encoding="utf-8")
        (articles_dir / f"{d}.json").write_text(json.dumps([a.to_dict() for a in arts]), encoding="utf-8")

    state_root = tmp_path / "state_v3"
    out_dir = tmp_path / "dev_v3"
    log_json = tmp_path / "improvement_log_v3.json"
    log_md = tmp_path / "improvement_log_v3.md"
    seen_path = tmp_path / "seen_days.json"
    fake = FakeV3LLMClient()

    code, entries = v3.run_dev_v3(
        cfg=cfg,
        days=days,
        state_root=state_root,
        out_dir=out_dir,
        log_json_path=log_json,
        log_md_path=log_md,
        pools_dir=pools_dir,
        articles_dir=articles_dir,
        seen_days_path=seen_path,
        client=fake,  # type: ignore[arg-type]
        fresh=True,
    )
    assert code == 0 and len(entries) == 5
    for r in range(1, 6):
        puz = json.loads((out_dir / f"round_{r}.json").read_text(encoding="utf-8"))
        assert check_puzzle(puz) == []
        assert (state_root / f"round_{r}" / "anchor_model.json").exists()
    assert (state_root / "round_0" / "anchor_model.json").exists()
    log_data = json.loads(log_json.read_text(encoding="utf-8"))
    for e in log_data:
        assert "before_means" in e and "after_means" in e
        assert "requested_mix" in e and "actual_mix" in e
        assert "plain_reason" in e and len(e["plain_reason"]) > 20
        assert "solves" in e
    # Model learned away from neutral Beta(2,2) prior inside the 5 rounds.
    r0 = v3.AnchorModel.load(state_root / "round_0")
    r5 = v3.AnchorModel.load(state_root / "round_5")
    assert r0.means() != r5.means()


def test_fresh_failure_never_overwrites_committed_logs_v3_and_v1(tmp_path: Path) -> None:
    cfg = config.load_config()
    days = list(cfg.dates.dev_days)
    articles_dir = tmp_path / "articles"
    pools_dir = tmp_path / "pools"
    articles_dir.mkdir()
    pools_dir.mkdir()
    for d in days:
        pool = _make_pool(day=d)
        arts = _make_articles(d, pool)
        (pools_dir / f"{d}.json").write_text(json.dumps([c.to_dict() for c in pool]), encoding="utf-8")
        (articles_dir / f"{d}.json").write_text(json.dumps([a.to_dict() for a in arts]), encoding="utf-8")

    # 1) v3 fresh failure on round 3 leaves sentinel outputs 100% intact.
    v3_out = tmp_path / "v3_out"
    v3_out.mkdir()
    (v3_out / "round_1.json").write_text('{"sentinel": "v3"}', encoding="utf-8")
    v3_json = tmp_path / "v3_log.json"
    v3_json.write_text('[{"sentinel": "v3_json"}]', encoding="utf-8")
    v3_md = tmp_path / "v3_log.md"
    v3_md.write_text("SENTINEL V3 MD\n", encoding="utf-8")
    v3_state = tmp_path / "v3_state"
    (v3_state / "round_5").mkdir(parents=True)
    (v3_state / "round_5" / "anchor_model.json").write_text('{"sentinel": "v3_state"}', encoding="utf-8")
    v3_seen = tmp_path / "v3_seen.json"
    v3_seen.write_text("{}", encoding="utf-8")

    with pytest.raises(RuntimeError, match="forced failure"):
        v3.run_dev_v3(
            cfg=cfg,
            days=days,
            state_root=v3_state,
            out_dir=v3_out,
            log_json_path=v3_json,
            log_md_path=v3_md,
            pools_dir=pools_dir,
            articles_dir=articles_dir,
            seen_days_path=v3_seen,
            client=FakeV3LLMClient(fail_at_call=25),  # type: ignore[arg-type]
            fresh=True,
        )
    assert (v3_out / "round_1.json").read_text(encoding="utf-8") == '{"sentinel": "v3"}'
    assert v3_json.read_text(encoding="utf-8") == '[{"sentinel": "v3_json"}]'
    assert v3_md.read_text(encoding="utf-8") == "SENTINEL V3 MD\n"
    assert (v3_state / "round_5" / "anchor_model.json").read_text(encoding="utf-8") == '{"sentinel": "v3_state"}'
    assert v3_seen.read_text(encoding="utf-8") == "{}"

    # 2) loop.run_suite fresh failure on round 3 leaves sentinel outputs 100% intact.
    l_out = tmp_path / "l_out"
    l_out.mkdir()
    (l_out / "round_1.json").write_text('{"sentinel": "v1"}', encoding="utf-8")
    l_json = tmp_path / "l_log.json"
    l_json.write_text('[{"sentinel": "v1_json"}]', encoding="utf-8")
    l_md = tmp_path / "l_log.md"
    l_md.write_text("SENTINEL V1 MD\n", encoding="utf-8")
    l_seen = tmp_path / "l_seen.json"
    l_seen.write_text("{}", encoding="utf-8")

    class FailingLoopClient(FakeV3LLMClient):
        def chat_json(self, model: str, messages: list[dict[str, str]], validator: Any, **kwargs: Any) -> tuple[Any, llm.ChatResult]:
            raise RuntimeError("forced loop failure")

    with pytest.raises(RuntimeError, match="forced loop failure"):
        loop.run_suite(
            cfg=cfg,
            days=days,
            state_dir=Path("creator_state/round_0"),
            out_dir=l_out,
            log_json_path=l_json,
            log_md_path=l_md,
            title="sentinel test",
            pools_dir=pools_dir,
            articles_dir=articles_dir,
            seen_days_path=l_seen,
            client=FailingLoopClient(),  # type: ignore[arg-type]
            fresh=True,
        )
    assert (l_out / "round_1.json").read_text(encoding="utf-8") == '{"sentinel": "v1"}'
    assert l_json.read_text(encoding="utf-8") == '[{"sentinel": "v1_json"}]'
    assert l_md.read_text(encoding="utf-8") == "SENTINEL V1 MD\n"
    assert l_seen.read_text(encoding="utf-8") == "{}"


def test_compare_heldout_v3_and_run_final_use_v3(tmp_path: Path) -> None:
    cfg = config.load_config()
    day = "2026-12-30"
    articles_dir = tmp_path / "articles"
    pools_dir = tmp_path / "pools"
    snaps_dir = tmp_path / "snapshots"
    articles_dir.mkdir()
    pools_dir.mkdir()
    snaps_dir.mkdir()
    pool = _make_pool(day=day)
    arts = _make_articles(day, pool)
    (pools_dir / f"{day}.json").write_text(json.dumps([c.to_dict() for c in pool]), encoding="utf-8")
    (articles_dir / f"{day}.json").write_text(json.dumps([a.to_dict() for a in arts]), encoding="utf-8")

    r0 = tmp_path / "r0"
    r5 = tmp_path / "r5"
    v3.default_anchor_model(0).save(r0)
    am5 = v3.default_anchor_model(5)
    am5.cells["own|high"].alpha = 8.0
    am5.save(r5)

    res = v3.compare_heldout_v3(
        cfg=cfg,
        day=day,
        r0_dir=r0,
        r5_dir=r5,
        out_dir=tmp_path / "heldout",
        pools_dir=pools_dir,
        articles_dir=articles_dir,
        client=FakeV3LLMClient(),  # type: ignore[arg-type]
    )
    assert set(res.keys()) == {"round_0", "round_5"}
    for lbl in ("round_0", "round_5"):
        puz = json.loads((tmp_path / "heldout" / f"{lbl}.json").read_text(encoding="utf-8"))
        assert check_puzzle(puz) == []
    assert (tmp_path / "heldout" / "report.md").exists()

    # Check run_final with v3 state dir and CLI flag parsing (>=40 unique articles for completeness).
    final_day = "2026-12-31"
    f_pool = _make_pool(day=final_day)
    f_arts = _make_articles(final_day, f_pool)
    for idx in range(25):
        topic = ("sports", "entertainment", "current_affairs")[idx % 3]
        f_arts.append(
            news.Article(
                article_id=f"extra-{idx}",
                title=f"Mercury{idx} Jupiter{idx} Saturn{idx} Neptune{idx} Venus{idx}",
                url=f"https://example.com/{final_day}/extra-{idx}",
                source="test",
                published_at_utc=f"{final_day}T13:30:00Z",
                published_date=final_day,
                topic=topic,
                text=" ".join(f"tok{idx}x{j}" for j in range(270)),
                word_count=270,
                provider="test",
            )
        )
    # Give pool articles unique titles and bodies so dedup keeps all 21 + 25 = 46 articles.
    f_arts = [
        news.Article(
            **{
                **a.to_dict(),
                "title": f"Uniq{i}A Uniq{i}B {a.title.split(' ', 1)[-1]}",
                "text": (
                    f"{a.text.split(' word ')[0]} "
                    + " ".join(f"art{i}w{j}" for j in range(260))
                )
                if a.article_id.startswith("art-")
                else a.text,
            }
        )
        for i, a in enumerate(f_arts)
    ]
    (pools_dir / f"{final_day}.json").write_text(json.dumps([c.to_dict() for c in f_pool]), encoding="utf-8")
    (snaps_dir / f"{final_day}.json").write_text(
        json.dumps([a.to_dict() for a in f_arts]),
        encoding="utf-8",
    )
    seen_p = tmp_path / "seen_final.json"
    code, entries = loop.run_final(
        cfg=cfg,
        days=[final_day],
        state_dir=r5,
        out_dir=tmp_path / "sub",
        log_json_path=tmp_path / "final.json",
        log_md_path=tmp_path / "final.md",
        pools_dir=pools_dir,
        snapshots_dir=snaps_dir,
        articles_dir=articles_dir,
        seen_days_path=seen_p,
        client=FakeV3LLMClient(),  # type: ignore[arg-type]
        now_ist=datetime(2027, 1, 2, 1, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))),
    )
    assert code == 0 and len(entries) == 1
    assert check_puzzle(json.loads((tmp_path / "sub" / "final-1.json").read_text(encoding="utf-8"))) == []

    # Verify CLI recognizes --use-v3, run-dev-v3, and compare-heldout-v3.
    parser = cli.build_parser()
    assert parser.parse_args(["run-final", "--use-v3"]).use_v3 is True
    assert parser.parse_args(["run-dev-v3", "--fresh"]).fresh is True
    assert parser.parse_args(["compare-heldout-v3", "--day", "2026-12-30"]).day == "2026-12-30"
