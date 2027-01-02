from __future__ import annotations

import json
import subprocess
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Sequence

from crossword import candidates, config, creator, llm, logs, model, news, player
from starter.check_puzzle import check as check_puzzle

DEFAULT_POOLS_DIR = Path("data/pools")
DEFAULT_ARTICLES_DIR = Path("data/articles")
DEFAULT_RATELIMITS_PATH = Path("data/ratelimits.json")
TOPIC_QUOTAS = {"sports": 3, "entertainment": 3, "current_affairs": 2}


def read_remaining_quota(ratelimits_path: Path = DEFAULT_RATELIMITS_PATH) -> dict[str, str]:
    if not ratelimits_path.exists():
        return {}
    raw = json.loads(ratelimits_path.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for m, info in sorted(raw.items()):
        hdrs = info.get("headers", {})
        rem_r = hdrs.get("x-ratelimit-remaining-requests", "?")
        lim_r = hdrs.get("x-ratelimit-limit-requests", "?")
        rst_r = hdrs.get("x-ratelimit-reset-requests", "?")
        rem_t = hdrs.get("x-ratelimit-remaining-tokens", "?")
        lim_t = hdrs.get("x-ratelimit-limit-tokens", "?")
        out[m] = f"RPD {rem_r}/{lim_r} (reset {rst_r}), TPM {rem_t}/{lim_t}"
    return out


def estimate_suite_cost(
    cfg: config.AppConfig,
    days: Sequence[str],
    pools_dir: Path = DEFAULT_POOLS_DIR,
) -> dict[str, dict[str, int]]:
    uncached_pools = sum(1 for d in days if not (pools_dir / f"{d}.json").exists())
    return {
        cfg.llm.creator_cheap_model: {
            "calls": uncached_pools * 6,
            "tokens": uncached_pools * 18_000,
        },
        cfg.llm.creator_model: {
            "calls": len(days) * 7,
            "tokens": len(days) * 18_000,
        },
        cfg.llm.player_model: {
            "calls": len(days) * 15,
            "tokens": len(days) * 11_000,
        },
    }


def _enrich_pool_roles(
    pool: list[candidates.WordCandidate],
    articles: Sequence[news.Article],
) -> list[candidates.WordCandidate]:
    """Populate name_role for cached pools when strict_quality is active."""
    by_id = {a.article_id: a for a in articles}
    out: list[candidates.WordCandidate] = []
    for c in pool:
        if c.name_role or not c.is_person_name:
            out.append(c)
            continue
        art = by_id.get(c.article_id)
        if art is None:
            out.append(c)
            continue
        _, _, role = candidates.extract_name_info(c.answer, f"{art.title}. {art.text}")
        out.append(
            candidates.WordCandidate(
                **{**c.to_dict(), "name_keys": c.name_keys, "name_role": role}
            )
        )
    return out


def _load_or_build_pool(
    day: str,
    articles: Sequence[news.Article],
    cfg: config.AppConfig,
    client: llm.GroqClient,
    pools_dir: Path,
) -> list[candidates.WordCandidate]:
    pool_path = pools_dir / f"{day}.json"
    if pool_path.exists():
        raw = json.loads(pool_path.read_text(encoding="utf-8"))
        return [candidates.WordCandidate.from_dict(item) for item in raw]
    pool, _, _ = candidates.propose_candidates(
        articles,
        news_date=day,
        client=client,
        model=cfg.llm.creator_cheap_model,
        batch_size=10,
        lead_words=120,
        max_articles=60,
        pace=True,
    )
    pools_dir.mkdir(parents=True, exist_ok=True)
    pool_path.write_text(json.dumps([c.to_dict() for c in pool], indent=2, ensure_ascii=False), encoding="utf-8")
    return pool


def _entry_from_saved_puzzle(round_idx: int, puzzle_path: Path, existing_entries: dict[int, dict[str, Any]]) -> dict[str, Any] | None:
    return existing_entries.get(round_idx)


def verify_frozen_player(cfg: config.AppConfig, fingerprint_path: Path = Path("player_fingerprint.txt")) -> str:
    expected = fingerprint_path.read_text(encoding="utf-8").strip()
    actual = player.compute_fingerprint(model=cfg.llm.player_model, theta=cfg.player_theta)
    if actual != expected:
        raise RuntimeError(f"player fingerprint mismatch: expected {expected[:12]}, got {actual[:12]}")
    return actual


def current_code_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def run_suite(
    cfg: config.AppConfig,
    days: Sequence[str],
    state_dir: Path,
    out_dir: Path,
    log_json_path: Path,
    log_md_path: Path,
    title: str,
    puzzle_prefix: str = "base",
    learning: bool = False,
    update_fn: Callable[[model.DifficultyModel, dict[str, Any], list[dict[str, Any]]], tuple[model.DifficultyModel, dict[str, Any], str]] | None = None,
    pools_dir: Path = DEFAULT_POOLS_DIR,
    articles_dir: Path = DEFAULT_ARTICLES_DIR,
    seen_days_path: Path = news.DEFAULT_SEEN_DAYS_PATH,
    client: llm.GroqClient | None = None,
    mark_seen_reason: str | None = "dev",
    wait_on_limit_max_s: float = 900.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    counters_path: Path | None = None,
    operation_name: str = "baseline",
    adaptive_help_level: bool = False,
    fresh: bool = False,
) -> tuple[int, list[dict[str, Any]]]:
    """Run rounds sequentially with full disk-cache resume, safe --fresh staging, and rate-limit pause."""
    import shutil
    import tempfile

    fp = verify_frozen_player(cfg)
    commit_hash = current_code_commit()
    llm_client = client or llm.GroqClient(
        cache_dir=cfg.llm.cache_dir,
        base_url=cfg.llm.base_url,
        timeout_s=cfg.llm.timeout_s,
        max_retries=cfg.llm.max_retries,
    )
    if fresh:
        stage_root = Path(tempfile.mkdtemp(prefix="suite_fresh_"))
        work_out = stage_root / "out"
        work_json = stage_root / "log.json"
        work_md = stage_root / "log.md"
        work_state_parent = stage_root / "state"
        work_state_parent.mkdir(parents=True, exist_ok=True)
    else:
        stage_root = None
        work_out = out_dir
        work_json = log_json_path
        work_md = log_md_path
        work_state_parent = state_dir.parent

    work_out.mkdir(parents=True, exist_ok=True)
    dm = model.DifficultyModel.load(state_dir)

    existing_list: list[dict[str, Any]] = []
    if not fresh and work_json.exists():
        existing_list = json.loads(work_json.read_text(encoding="utf-8"))
    existing_by_round = {} if fresh else {int(e["round"]): e for e in existing_list}

    entries: list[dict[str, Any]] = []
    recent_answers: set[str] = set()
    try:
        for round_idx, day in enumerate(days, start=1):
            puzzle_path = work_out / f"round_{round_idx}.json"
            if not fresh and puzzle_path.exists() and round_idx in existing_by_round:
                saved = json.loads(puzzle_path.read_text(encoding="utf-8"))
                if not check_puzzle(saved):
                    print(f"RESUME R{round_idx} ({day}): already completed and PASS checker, skipping.")
                    entries.append(existing_by_round[round_idx])
                    recent_answers.update(w["answer"] for w in saved["words"])
                    if learning:
                        next_state = work_state_parent / f"round_{round_idx}"
                        if (next_state / "difficulty_model.json").exists():
                            dm = model.DifficultyModel.load(next_state)
                    continue

            before_calls = llm_client.stats.live_calls
            before_toks = llm_client.stats.total_tokens

            try:
                arts = news.filter_usable(
                    news.load_articles_file(articles_dir / f"{day}.json"),
                    day,
                    min_words=cfg.min_article_words,
                )
                pool = _load_or_build_pool(day, arts, cfg, llm_client, pools_dir)
                strict_q = dm.policy.help_level >= 1
                if strict_q:
                    pool = _enrich_pool_roles(pool, arts)
                by_ans = {c.answer: c for c in pool}

                last_pred: dict[str, dict[str, float]] = {}

                def choose_fn(lays: list[Any]) -> tuple[Any, dict[str, str]]:
                    lay, styles, pred = creator.choose_layout_and_styles(
                        lays,
                        by_ans,
                        dm,
                        seed=cfg.seed + round_idx * 101,
                        n_runs=dm.policy.mc_runs,
                        recent_answers=recent_answers,
                    )
                    last_pred.clear()
                    last_pred.update(pred)
                    return lay, styles

                def _clue_call(reqs: list[Any]) -> dict[str, str]:
                    if dm.policy.help_level == 0:
                        return candidates.generate_clues(
                            reqs, client=llm_client, model=cfg.llm.creator_model, batch_size=6, pace=True
                        )
                    return candidates.generate_clues(
                        reqs,
                        client=llm_client,
                        model=cfg.llm.creator_model,
                        batch_size=6,
                        pace=True,
                        help_level=dm.policy.help_level,
                    )

                verified = candidates.build_verified_puzzle_layout(
                    pool=pool,
                    choose_layout_fn=choose_fn,
                    clue_fn=_clue_call,
                    judge_fn=lambda items: candidates.judge_clues(
                        items, client=llm_client, model=cfg.llm.creator_model, pace=True
                    ),
                    seed=cfg.seed + round_idx * 101,
                    k=15,
                    topic_quotas=TOPIC_QUOTAS,
                    max_loops=3,
                    extra_loops=3,
                    strict_quality=strict_q,
                )

                puzzle_id = f"{puzzle_prefix}-{round_idx}"
                puzzle = creator.assemble_puzzle(
                    puzzle_id=puzzle_id,
                    news_date=day,
                    layout=verified.layout,
                    clues=verified.clues,
                    styles=verified.styles,
                    by_answer=by_ans,
                )
                pub = creator.puzzle_public(puzzle)
                answers = {w["id"]: w["answer"] for w in puzzle["words"]}

                plays: list[dict[str, Any]] = []
                details: list[dict[str, Any]] = []
                for persona in logs.PERSONAS:
                    corpus = player.build_corpus(arts, persona)
                    res = player.play_puzzle(
                        puzzle_pub=pub,
                        persona=persona,
                        corpus=corpus,
                        client=llm_client,
                        model=cfg.llm.player_model,
                        answer_checker=lambda wid, guess: guess == answers[wid],
                        theta=cfg.player_theta,
                    )
                    plays.append(res["play"])
                    details.append(res)

                puzzle["plays"] = plays
                errs = check_puzzle(puzzle)
                if errs:
                    raise RuntimeError(f"puzzle failed checker on R{round_idx} ({day}): {errs}")

            except llm.RateLimitPauseError as exc:
                if not fresh and exc.retry_after_s is not None and exc.retry_after_s <= wait_on_limit_max_s:
                    print(f"RATE LIMIT on {exc.model}; waiting {exc.retry_after_s:.0f}s then resuming...")
                    sleep_fn(exc.retry_after_s + 2.0)
                    return run_suite(
                        cfg=cfg,
                        days=days,
                        state_dir=state_dir,
                        out_dir=out_dir,
                        log_json_path=log_json_path,
                        log_md_path=log_md_path,
                        title=title,
                        puzzle_prefix=puzzle_prefix,
                        learning=learning,
                        update_fn=update_fn,
                        pools_dir=pools_dir,
                        articles_dir=articles_dir,
                        seen_days_path=seen_days_path,
                        client=llm_client,
                        mark_seen_reason=mark_seen_reason,
                        wait_on_limit_max_s=wait_on_limit_max_s,
                        sleep_fn=sleep_fn,
                        counters_path=counters_path,
                        operation_name=operation_name,
                        adaptive_help_level=adaptive_help_level,
                        fresh=False,
                    )
                print(
                    f"PAUSED on rate limit ({exc.model}, retry_after={exc.retry_after_s}s). "
                    f"Completed {len(entries)}/{len(days)} rounds. Re-run the exact same command to resume from cache."
                )
                if not fresh:
                    logs.write_log(entries, work_json, work_md, title=title)
                return 3, entries

            puzzle_path.write_text(json.dumps(puzzle, indent=2, ensure_ascii=False), encoding="utf-8")
            if not fresh and mark_seen_reason:
                news.mark_day_seen(day, reason=mark_seen_reason, path=seen_days_path)

            solves = {p["persona"]: int(p["words_solved"]) for p in plays}
            gave_up = {p["persona"]: bool(p["gave_up"]) for p in plays}
            pred_means = {p: float(last_pred[p]["mean_solves"]) for p in logs.PERSONAS}
            total_dist = sum(abs(solves[p] - cfg.target_center) for p in logs.PERSONAS)
            in_band = sum(1 for p in logs.PERSONAS if cfg.target_band[0] <= solves[p] <= cfg.target_band[1])
            comp = {
                "topics": dict(sorted(Counter(w["topic"] for w in puzzle["words"]).items())),
                "tiers": dict(sorted(Counter(by_ans[w["answer"]].tier for w in puzzle["words"]).items())),
                "styles": dict(sorted(Counter(verified.styles.values()).items())),
            }

            cell_deltas: dict[str, Any] = {}
            cal_error: dict[str, float] = {}
            censored_count = 0
            help_before = dm.policy.help_level
            help_after = help_before
            change_summary = "learning off (frozen round-0 state)"
            if learning:
                word_meta = {w["answer"]: (by_ans[w["answer"]].tier, verified.styles[w["answer"]]) for w in puzzle["words"]}
                prev_comp = entries[-1]["composition"] if entries else None
                if update_fn is not None:
                    dm, cell_deltas, change_summary = update_fn(dm, puzzle, details)
                else:
                    dm, upd = model.update_from_round(
                        dm,
                        puzzle,
                        word_meta=word_meta,
                        pred=pred_means,
                        prev_composition=prev_comp,
                        curr_composition=comp,
                    )
                    cell_deltas = upd["cell_deltas"]
                    cal_error = upd["calibration_error"]
                    censored_count = upd["censored_count"]
                    change_summary = upd["plain_summary"]
                    if adaptive_help_level:
                        dm, hl_reason = model.update_help_level(dm, solves)
                        help_after = dm.policy.help_level
                        change_summary = f"{change_summary} {hl_reason}"
                    dm.save(work_state_parent / f"round_{dm.version}")

            entry = {
                "round": round_idx,
                "news_date": day,
                "puzzle_id": puzzle_id,
                "solves": solves,
                "gave_up": gave_up,
                "total_dist_to_target": round(total_dist, 3),
                "personas_in_band": in_band,
                "predicted": {p: round(pred_means[p], 3) for p in logs.PERSONAS},
                "calibration_error": cal_error,
                "censored_count": censored_count,
                "cell_deltas": cell_deltas,
                "change_summary": change_summary,
                "composition": comp,
                "judge_loops": verified.loops_used,
                "judge_rejections": len(verified.rejected_events),
                "player_fingerprint": fp,
                "code_commit": commit_hash,
                "live_calls": llm_client.stats.live_calls - before_calls,
                "total_tokens": llm_client.stats.total_tokens - before_toks,
            }
            if adaptive_help_level or help_before != 0 or help_after != 0:
                entry["help_level_used"] = help_before
                entry["help_level_next"] = help_after
            entries.append(entry)
            recent_answers.update(w["answer"] for w in puzzle["words"])
            logs.write_log(entries, work_json, work_md, title=title)
            print(
                f"R{round_idx} {day} PASS | spo={solves['sports_fan']} ent={solves['entertainment_fan']} "
                f"ca={solves['current_affairs_fan']} | in_band={in_band}/3 | "
                f"calls={entry['live_calls']} tok={entry['total_tokens']}"
            )

        if fresh:
            # Promote staged outputs ONLY after ALL rounds succeed.
            if out_dir.exists():
                shutil.rmtree(out_dir)
            shutil.move(str(work_out), str(out_dir))
            log_json_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(work_json), str(log_json_path))
            shutil.move(str(work_md), str(log_md_path))
            if learning:
                for sub in work_state_parent.glob("round_*"):
                    dst = state_dir.parent / sub.name
                    if dst.exists():
                        shutil.rmtree(dst)
                    shutil.move(str(sub), str(dst))
            if mark_seen_reason:
                for day in days:
                    news.mark_day_seen(day, reason=mark_seen_reason, path=seen_days_path)
    finally:
        if stage_root is not None and stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)

    if counters_path is not None and entries:
        data: dict[str, Any] = {}
        if counters_path.exists():
            data = json.loads(counters_path.read_text(encoding="utf-8"))
        data[operation_name] = {
            "tokens_per_day": int(sum(e["total_tokens"] for e in entries) / len(entries)),
            "calls_per_day": int(sum(e["live_calls"] for e in entries) / len(entries)),
        }
        counters_path.parent.mkdir(parents=True, exist_ok=True)
        counters_path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    return 0, entries


def run_final(
    cfg: config.AppConfig,
    days: Sequence[str] | None = None,
    state_dir: Path = Path("creator_state/v2/round_5"),
    out_dir: Path = Path("submission"),
    log_json_path: Path = Path("logs/final_log.json"),
    log_md_path: Path = Path("logs/final_log.md"),
    pools_dir: Path = DEFAULT_POOLS_DIR,
    snapshots_dir: Path = news.DEFAULT_SNAPSHOTS_DIR,
    articles_dir: Path = DEFAULT_ARTICLES_DIR,
    seen_days_path: Path = news.DEFAULT_SEEN_DAYS_PATH,
    client: llm.GroqClient | None = None,
    wait_on_limit_max_s: float = 900.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    now_ist: Any | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    """Run final 3 unseen complete days with frozen state (supports v1, v2, or v3 anchor_model)."""
    fp = verify_frozen_player(cfg)
    commit_hash = current_code_commit()
    target_days = list(days or cfg.dates.final_days)
    is_v3_state = (state_dir / "anchor_model.json").exists()
    if is_v3_state:
        from crossword import v3
        am = v3.AnchorModel.load(state_dir)
        dm = None
    else:
        am = None
        dm = model.DifficultyModel.load(state_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    existing_list: list[dict[str, Any]] = []
    if log_json_path.exists():
        existing_list = json.loads(log_json_path.read_text(encoding="utf-8"))
    existing_by_round = {int(e["round"]): e for e in existing_list}

    # Preflight ALL unfinished days BEFORE making any LLM call.
    finished_puzzles: dict[int, dict[str, Any]] = {}
    loaded_articles: dict[str, list[news.Article]] = {}
    for idx, day in enumerate(target_days, start=1):
        out_path = out_dir / f"final-{idx}.json"
        if out_path.exists():
            saved = json.loads(out_path.read_text(encoding="utf-8"))
            if (
                saved.get("puzzle_id") == f"final-{idx}"
                and saved.get("news_date") == day
                and not check_puzzle(saved)
            ):
                finished_puzzles[idx] = saved
                continue
        # Raises ValueError / FileNotFoundError if seen, incomplete, or missing.
        loaded_articles[day] = news.load_day_for_final(
            day,
            snapshots_dir=snapshots_dir,
            articles_dir=articles_dir,
            seen_days_path=seen_days_path,
            min_words=cfg.min_article_words,
            now_ist=now_ist,
        )

    llm_client = client or llm.GroqClient(
        cache_dir=cfg.llm.cache_dir,
        base_url=cfg.llm.base_url,
        timeout_s=cfg.llm.timeout_s,
        max_retries=cfg.llm.max_retries,
    )

    entries: list[dict[str, Any]] = []
    recent_answers: set[str] = set()
    title = "Final Run Log (round_5 frozen, learning off)"

    for idx, day in enumerate(target_days, start=1):
        puzzle_id = f"final-{idx}"
        out_path = out_dir / f"{puzzle_id}.json"
        if idx in finished_puzzles:
            print(f"SKIP {puzzle_id} ({day}): already completed and PASS checker.")
            saved = finished_puzzles[idx]
            recent_answers.update(w["answer"] for w in saved["words"])
            if idx in existing_by_round:
                entries.append(existing_by_round[idx])
            continue

        before_calls = llm_client.stats.live_calls
        before_toks = llm_client.stats.total_tokens
        arts = loaded_articles[day]
        try:
            pool = _load_or_build_pool(day, arts, cfg, llm_client, pools_dir)
            pool = _enrich_pool_roles(pool, arts)
            if is_v3_state and am is not None:
                puzzle, _, meta = v3._run_one_v3_puzzle(
                    puzzle_id=puzzle_id,
                    day=day,
                    arts=arts,
                    pool=pool,
                    am=am,
                    cfg=cfg,
                    llm_client=llm_client,
                    seed=cfg.seed + idx * 101,
                    recent_answers=recent_answers,
                    fp=fp,
                    commit_hash=commit_hash,
                )
                out_path.write_text(json.dumps(puzzle, indent=2, ensure_ascii=False), encoding="utf-8")
                news.mark_day_seen(day, reason="final", path=seen_days_path)
                by_ans_v3 = {c.answer: c for c in pool}
                entry = {
                    "round": idx,
                    **meta,
                    "calibration_error": {},
                    "censored_count": 0,
                    "cell_deltas": {},
                    "change_summary": "final run (learning off, frozen v3 anchor_model state)",
                    "composition": {
                        "topics": dict(sorted(Counter(w["topic"] for w in puzzle["words"]).items())),
                        "tiers": dict(sorted(Counter(by_ans_v3[w["answer"]].tier for w in puzzle["words"]).items())),
                        "styles": meta["actual_mix"],
                        "anchors": meta["actual_mix"],
                    },
                }
                entries.append(entry)
                recent_answers.update(w["answer"] for w in puzzle["words"])
                logs.write_log(entries, log_json_path, log_md_path, title=title)
                print(
                    f"{puzzle_id} {day} PASS (v3) | spo={meta['solves']['sports_fan']} "
                    f"ent={meta['solves']['entertainment_fan']} ca={meta['solves']['current_affairs_fan']} | "
                    f"in_band={meta['personas_in_band']}/3 | req={meta['requested_mix']} act={meta['actual_mix']} | "
                    f"calls={meta['live_calls']} tok={meta['total_tokens']}"
                )
                continue
            by_ans = {c.answer: c for c in pool}
            last_pred: dict[str, dict[str, float]] = {}

            def choose_fn(lays: list[Any]) -> tuple[Any, dict[str, str]]:
                lay, styles, pred = creator.choose_layout_and_styles(
                    lays,
                    by_ans,
                    dm,
                    seed=cfg.seed + idx * 101,
                    n_runs=dm.policy.mc_runs,
                    recent_answers=recent_answers,
                )
                last_pred.clear()
                last_pred.update(pred)
                return lay, styles

            def _clue_call(reqs: list[Any]) -> dict[str, str]:
                if dm.policy.help_level == 0:
                    return candidates.generate_clues(
                        reqs, client=llm_client, model=cfg.llm.creator_model, batch_size=6, pace=True
                    )
                return candidates.generate_clues(
                    reqs,
                    client=llm_client,
                    model=cfg.llm.creator_model,
                    batch_size=6,
                    pace=True,
                    help_level=dm.policy.help_level,
                )

            verified = candidates.build_verified_puzzle_layout(
                pool=pool,
                choose_layout_fn=choose_fn,
                clue_fn=_clue_call,
                judge_fn=lambda items: candidates.judge_clues(
                    items, client=llm_client, model=cfg.llm.creator_model, pace=True
                ),
                seed=cfg.seed + idx * 101,
                k=15,
                topic_quotas=TOPIC_QUOTAS,
                max_loops=3,
                extra_loops=8,
                strict_quality=True,
            )

            puzzle = creator.assemble_puzzle(
                puzzle_id=puzzle_id,
                news_date=day,
                layout=verified.layout,
                clues=verified.clues,
                styles=verified.styles,
                by_answer=by_ans,
            )
            pub = creator.puzzle_public(puzzle)
            answers = {w["id"]: w["answer"] for w in puzzle["words"]}

            plays: list[dict[str, Any]] = []
            for persona in logs.PERSONAS:
                corpus = player.build_corpus(arts, persona)
                res = player.play_puzzle(
                    puzzle_pub=pub,
                    persona=persona,
                    corpus=corpus,
                    client=llm_client,
                    model=cfg.llm.player_model,
                    answer_checker=lambda wid, guess: guess == answers[wid],
                    theta=cfg.player_theta,
                )
                plays.append(res["play"])

            puzzle["plays"] = plays
            errs = check_puzzle(puzzle)
            if errs:
                raise RuntimeError(f"final puzzle {puzzle_id} ({day}) failed checker: {errs}")
        except llm.RateLimitPauseError as exc:
            if exc.retry_after_s is not None and exc.retry_after_s <= wait_on_limit_max_s:
                print(f"RATE LIMIT on {exc.model}; waiting {exc.retry_after_s:.0f}s then resuming...")
                sleep_fn(exc.retry_after_s + 2.0)
                return run_final(
                    cfg=cfg,
                    days=target_days,
                    state_dir=state_dir,
                    out_dir=out_dir,
                    log_json_path=log_json_path,
                    log_md_path=log_md_path,
                    pools_dir=pools_dir,
                    snapshots_dir=snapshots_dir,
                    articles_dir=articles_dir,
                    seen_days_path=seen_days_path,
                    client=llm_client,
                    wait_on_limit_max_s=wait_on_limit_max_s,
                    sleep_fn=sleep_fn,
                    now_ist=now_ist,
                )
            print(
                f"PAUSED on rate limit ({exc.model}, retry_after={exc.retry_after_s}s). "
                "Re-run the exact same command to resume from cache."
            )
            logs.write_log(entries, log_json_path, log_md_path, title=title)
            return 3, entries

        # Write puzzle and mark day seen ONLY after checker passes.
        out_path.write_text(json.dumps(puzzle, indent=2, ensure_ascii=False), encoding="utf-8")
        news.mark_day_seen(day, reason="final", path=seen_days_path)

        solves = {p["persona"]: int(p["words_solved"]) for p in plays}
        gave_up = {p["persona"]: bool(p["gave_up"]) for p in plays}
        pred_means = {p: float(last_pred[p]["mean_solves"]) for p in logs.PERSONAS}
        total_dist = sum(abs(solves[p] - cfg.target_center) for p in logs.PERSONAS)
        in_band = sum(1 for p in logs.PERSONAS if cfg.target_band[0] <= solves[p] <= cfg.target_band[1])
        comp = {
            "topics": dict(sorted(Counter(w["topic"] for w in puzzle["words"]).items())),
            "tiers": dict(sorted(Counter(by_ans[w["answer"]].tier for w in puzzle["words"]).items())),
            "styles": dict(sorted(Counter(verified.styles.values()).items())),
        }
        entry = {
            "round": idx,
            "news_date": day,
            "puzzle_id": puzzle_id,
            "solves": solves,
            "gave_up": gave_up,
            "total_dist_to_target": round(total_dist, 3),
            "personas_in_band": in_band,
            "predicted": {p: round(pred_means[p], 3) for p in logs.PERSONAS},
            "calibration_error": {},
            "censored_count": 0,
            "cell_deltas": {},
            "change_summary": "final run (learning off, frozen round_5 state)",
            "composition": comp,
            "judge_loops": verified.loops_used,
            "judge_rejections": len(verified.rejected_events),
            "player_fingerprint": fp,
            "code_commit": commit_hash,
            "live_calls": llm_client.stats.live_calls - before_calls,
            "total_tokens": llm_client.stats.total_tokens - before_toks,
        }
        entries.append(entry)
        recent_answers.update(w["answer"] for w in puzzle["words"])
        logs.write_log(entries, log_json_path, log_md_path, title=title)
        print(
            f"{puzzle_id} {day} PASS | spo={solves['sports_fan']} ent={solves['entertainment_fan']} "
            f"ca={solves['current_affairs_fan']} | in_band={in_band}/3 | "
            f"calls={entry['live_calls']} tok={entry['total_tokens']}"
        )
    return 0, entries
