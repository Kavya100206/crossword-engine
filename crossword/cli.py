from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from crossword import budget, config, llm, loop, news, v3
from starter.check_puzzle import check as check_puzzle


def _cmd_check(files: list[str]) -> int:
    bad = False
    for f in files:
        try:
            data = json.loads(Path(f).read_text(encoding="utf-8"))
            errs = check_puzzle(data)
        except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
            errs = [f"bad format: {type(exc).__name__}: {exc}"]
        bad |= bool(errs)
        print(f"{'FAIL' if errs else 'PASS'} {f}")
        for msg in errs:
            print(f"  - {msg}")
    return 1 if bad else 0


def _cmd_models(cfg: config.AppConfig) -> int:
    client = llm.GroqClient(
        cache_dir=cfg.llm.cache_dir,
        base_url=cfg.llm.base_url,
        timeout_s=cfg.llm.timeout_s,
        max_retries=cfg.llm.max_retries,
    )
    models = client.list_models()
    print(f"Available models ({len(models)}):")
    for m in models:
        print(f"  - {m.get('id')} (owner={m.get('owned_by')}, ctx={m.get('context_window')})")
    print(
        f"Configured: creator={cfg.llm.creator_model}, "
        f"creator_cheap={cfg.llm.creator_cheap_model}, player={cfg.llm.player_model}"
    )
    return 0


def _cmd_ping(cfg: config.AppConfig, role: str, model_override: str | None) -> int:
    role_map = {
        "creator": cfg.llm.creator_model,
        "creator-cheap": cfg.llm.creator_cheap_model,
        "player": cfg.llm.player_model,
    }
    model = model_override or role_map[role]
    client = llm.GroqClient(
        cache_dir=cfg.llm.cache_dir,
        base_url=cfg.llm.base_url,
        timeout_s=cfg.llm.timeout_s,
        max_retries=cfg.llm.max_retries,
    )
    res = client.chat(
        model=model,
        messages=[{"role": "user", "content": "Reply with the single word: PONG"}],
        temperature=0.0,
        max_tokens=16,
    )
    print(
        f"model={res.model} cached={res.cached} reply={res.content.strip()!r} "
        f"tokens={res.total_tokens} (prompt={res.prompt_tokens}, completion={res.completion_tokens}) "
        f"live_calls={client.stats.live_calls} cache_hits={client.stats.cache_hits}"
    )
    if res.rate_limits:
        print(f"rate_limits={json.dumps(res.rate_limits, sort_keys=True)}")
    return 0


def _cmd_fetch(
    cfg: config.AppConfig,
    days: list[str] | None,
    max_per_topic: int,
    refresh: bool,
) -> int:
    target_days = days or list(cfg.dates.dev_days) + list(cfg.dates.final_days)
    data = news.fetch_days(
        target_days,
        max_per_topic=max_per_topic,
        refresh_feeds=refresh,
    )
    for mw in (400, 250):
        print(f"\n=== Usable articles (min_words={mw}) ===")
        print("date       | tot | spo | ent |  ca | >18 | ist | complete | providers / note")
        for day in target_days:
            s = news.summarize_day(day, data.get(day, []), min_words=mw)
            prov = ",".join(f"{k}:{v}" for k, v in s["providers"].items()) or "none"
            flag = "yes" if s["complete"] else "no "
            print(
                f"{day} | {s['total']:3d} | {s['sports']:3d} | {s['entertainment']:3d} | "
                f"{s['current_affairs']:3d} | {s['after_18_ist']:3d} | {s['ist_verified']:3d} | "
                f"{flag}      | {prov} ({s['status']})"
            )
    return 0


def _cmd_snapshot(cfg: config.AppConfig, day: str, max_per_topic: int) -> int:
    try:
        s = news.snapshot_day(
            day,
            min_words=cfg.min_article_words,
            max_per_topic=max_per_topic,
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR {exc}")
        return 1
    prov = ",".join(f"{k}:{v}" for k, v in s["providers"].items()) or "none"
    print(
        f"SNAPSHOT {day} saved (not marked seen): "
        f"total={s['total']} sports={s['sports']} entertainment={s['entertainment']} "
        f"current_affairs={s['current_affairs']} other={s['other']} "
        f"after_18_ist={s['after_18_ist']} min_words={s['min_words']} providers={prov}"
    )
    return 0


def _cmd_baseline(cfg: config.AppConfig, yes: bool, fresh: bool = False) -> int:
    ok, msg = budget.check_yes_gate("baseline", num_days=len(cfg.dates.dev_days), yes=yes)
    print(msg)
    per_model = loop.estimate_suite_cost(cfg, cfg.dates.dev_days)
    remaining = loop.read_remaining_quota()
    print("Per-model estimate vs remaining quota:")
    for m, est in per_model.items():
        rem = remaining.get(m, "unknown")
        print(f"  - {m}: ~{est['calls']} calls / ~{est['tokens']:,} tok | last remaining: {rem}")
    if not ok:
        return 2
    try:
        code, _ = loop.run_suite(
            cfg=cfg,
            days=cfg.dates.dev_days,
            state_dir=Path("creator_state/round_0"),
            out_dir=Path("logs/baseline"),
            log_json_path=Path("logs/baseline_log.json"),
            log_md_path=Path("logs/baseline_log.md"),
            title="Frozen Baseline Log (learning off, round-0 state)",
            puzzle_prefix="base",
            learning=False,
            mark_seen_reason="baseline-dev",
            counters_path=budget.DEFAULT_COUNTERS_PATH,
            operation_name="baseline",
            fresh=fresh,
        )
    except FileNotFoundError as exc:
        print(f"ERROR {exc}")
        return 1
    return code


def _cmd_compare_heldout(cfg: config.AppConfig, yes: bool, day: str) -> int:
    per_model = loop.estimate_suite_cost(cfg, [day, day])
    remaining = loop.read_remaining_quota()
    print(f"Held-out comparison on {day} (round_0 vs round_5, learning OFF, same frozen player):")
    for m, est in per_model.items():
        print(f"  - {m}: ~{est['calls']} calls / ~{est['tokens']:,} tok | last remaining: {remaining.get(m, 'unknown')}")
    if not yes:
        print("Re-run with --yes to proceed (do not run until after F7 and quota allows).")
        return 2
    code0, e0 = loop.run_suite(
        cfg=cfg,
        days=[day],
        state_dir=Path("creator_state/round_0"),
        out_dir=Path("logs/heldout/round_0"),
        log_json_path=Path("logs/heldout_round_0.json"),
        log_md_path=Path("logs/heldout_round_0.md"),
        title=f"Held-out {day} (round_0, learning off)",
        puzzle_prefix="heldout-r0",
        learning=False,
        mark_seen_reason=None,
    )
    if code0 != 0:
        return code0
    code5, e5 = loop.run_suite(
        cfg=cfg,
        days=[day],
        state_dir=Path("creator_state/round_5"),
        out_dir=Path("logs/heldout/round_5"),
        log_json_path=Path("logs/heldout_round_5.json"),
        log_md_path=Path("logs/heldout_round_5.md"),
        title=f"Held-out {day} (round_5, learning off)",
        puzzle_prefix="heldout-r5",
        learning=False,
        mark_seen_reason=None,
    )
    if code5 == 0 and e0 and e5:
        print(f"HELDOUT {day}: round_0 in_band={e0[0]['personas_in_band']}/3 dist={e0[0]['total_dist_to_target']} | round_5 in_band={e5[0]['personas_in_band']}/3 dist={e5[0]['total_dist_to_target']}")
    return code5


def _cmd_run_dev(cfg: config.AppConfig, yes: bool, fresh: bool = False) -> int:
    ok, msg = budget.check_yes_gate("run-dev", num_days=len(cfg.dates.dev_days), yes=yes)
    print(msg)
    per_model = loop.estimate_suite_cost(cfg, cfg.dates.dev_days)
    remaining = loop.read_remaining_quota()
    print("Per-model estimate vs remaining quota:")
    for m, est in per_model.items():
        rem = remaining.get(m, "unknown")
        print(f"  - {m}: ~{est['calls']} calls / ~{est['tokens']:,} tok | last remaining: {rem}")
    if not ok:
        return 2
    try:
        code, _ = loop.run_suite(
            cfg=cfg,
            days=cfg.dates.dev_days,
            state_dir=Path("creator_state/round_0"),
            out_dir=Path("logs/dev"),
            log_json_path=Path("logs/improvement_log.json"),
            log_md_path=Path("logs/improvement_log.md"),
            title="Improvement Log (run-dev, learning on)",
            puzzle_prefix="dev",
            learning=True,
            mark_seen_reason="dev",
            counters_path=budget.DEFAULT_COUNTERS_PATH,
            operation_name="run-dev",
            fresh=fresh,
        )
    except FileNotFoundError as exc:
        print(f"ERROR {exc}")
        return 1
    return code


def _cmd_run_dev_v2(cfg: config.AppConfig, yes: bool, fresh: bool) -> int:
    ok, msg = budget.check_yes_gate("run-dev-v2", num_days=len(cfg.dates.dev_days), yes=yes)
    print(msg)
    per_model = loop.estimate_suite_cost(cfg, cfg.dates.dev_days)
    remaining = loop.read_remaining_quota()
    print("Per-model estimate vs remaining quota:")
    for m, est in per_model.items():
        rem = remaining.get(m, "unknown")
        print(f"  - {m}: ~{est['calls']} calls / ~{est['tokens']:,} tok | last remaining: {rem}")
    if not ok:
        return 2
    v2_r0 = Path("creator_state/v2/round_0")
    if not (v2_r0 / "difficulty_model.json").exists():
        import shutil
        v2_r0.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(Path("creator_state/round_0"), v2_r0)
    code, _ = loop.run_suite(
        cfg=cfg,
        days=cfg.dates.dev_days,
        state_dir=v2_r0,
        out_dir=Path("logs/dev_v2"),
        log_json_path=Path("logs/improvement_log_v2.json"),
        log_md_path=Path("logs/improvement_log_v2.md"),
        title="Improvement Log v2 (adaptive help_level, learning on)",
        puzzle_prefix="dev-v2",
        learning=True,
        mark_seen_reason="dev-v2",
        counters_path=budget.DEFAULT_COUNTERS_PATH,
        operation_name="run-dev-v2",
        adaptive_help_level=True,
        fresh=fresh,
    )
    return code


def _cmd_run_dev_v3(cfg: config.AppConfig, yes: bool, fresh: bool = False) -> int:
    ok, msg = budget.check_yes_gate("run-dev-v3", num_days=len(cfg.dates.dev_days), yes=yes)
    print(msg)
    print("State dir: creator_state/v3/ (4-cell anchor, Beta(2,2) neutral start, strict quality checks ON)")
    per_model = loop.estimate_suite_cost(cfg, cfg.dates.dev_days)
    remaining = loop.read_remaining_quota()
    print("Per-model estimate vs remaining quota:")
    for m, est in per_model.items():
        rem = remaining.get(m, "unknown")
        print(f"  - {m}: ~{est['calls']} calls / ~{est['tokens']:,} tok | last remaining: {rem}")
    if not ok:
        return 2
    code, _ = v3.run_dev_v3(cfg=cfg, fresh=fresh)
    return code


def _cmd_compare_heldout_v3(cfg: config.AppConfig, yes: bool, day: str) -> int:
    per_model = loop.estimate_suite_cost(cfg, [day, day])
    # Both states share the exact same candidate pool for `day`, so creator_cheap runs at most once.
    pool_est = loop.estimate_suite_cost(cfg, [day])[cfg.llm.creator_cheap_model]
    per_model[cfg.llm.creator_cheap_model] = pool_est
    remaining = loop.read_remaining_quota()
    print(f"Held-out v3 comparison on {day} (round_0 vs learned v3, same candidate pool, learning OFF):")
    for m, est in per_model.items():
        print(f"  - {m}: ~{est['calls']} calls / ~{est['tokens']:,} tok | last remaining: {remaining.get(m, 'unknown')}")
    if not yes:
        print("Re-run with --yes to proceed (do not run until Phase 4 is approved).")
        return 2
    res = v3.compare_heldout_v3(cfg=cfg, day=day)
    r0, r5 = res["round_0"], res["round_5"]
    print(
        f"HELDOUT-V3 {day}: round_0 in_band={r0['personas_in_band']}/3 dist={r0['total_dist_to_target']} | "
        f"round_5 in_band={r5['personas_in_band']}/3 dist={r5['total_dist_to_target']}"
    )
    return 0


def _cmd_build_v3_offline(out_dir: Path) -> int:
    summary = v3.build_v3_offline_state(out_dir=out_dir)
    print(
        f"Built {out_dir} (prior={summary['prior']}, "
        f"raw={summary['raw_attempts']}, deduped={summary['deduped_attempts']}, "
        f"dupes_removed={summary['duplicates_removed']})"
    )
    for k, cs in summary["cells"].items():
        print(
            f"  - {k}: n={cs['n']} solved={cs['solved']} "
            f"emp={cs['empirical_rate']} Beta({cs['alpha']:.0f},{cs['beta']:.0f}) mean={cs['posterior_mean']}"
        )
    return 0


def _cmd_run_final(
    cfg: config.AppConfig,
    yes: bool,
    state_dir: Path | None = None,
    use_v1: bool = False,
    use_v3: bool = False,
    days: list[str] | None = None,
) -> int:
    if use_v1 and use_v3:
        print("ERROR pass at most one of --use-v1 or --use-v3")
        return 1
    if use_v3:
        chosen_state = Path("creator_state/v3/round_5")
    elif use_v1:
        chosen_state = Path("creator_state/round_5")
    else:
        chosen_state = state_dir or Path("creator_state/v2/round_5")
    chosen_days = list(days) if days else list(cfg.dates.final_days)
    ok, msg = budget.check_yes_gate("run-final", num_days=len(chosen_days), yes=yes)
    print(msg)
    print(f"State dir: {chosen_state} (learning off, strict quality checks ON)")
    print(f"Days: {', '.join(chosen_days)} (numbered final-1..final-{len(chosen_days)})")
    per_model = loop.estimate_suite_cost(cfg, chosen_days)
    remaining = loop.read_remaining_quota()
    print("Per-model estimate vs remaining quota:")
    for m, est in per_model.items():
        rem = remaining.get(m, "unknown")
        print(f"  - {m}: ~{est['calls']} calls / ~{est['tokens']:,} tok | last remaining: {rem}")
    if not ok:
        return 2
    try:
        code, _ = loop.run_final(cfg=cfg, days=chosen_days, state_dir=chosen_state)
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR {exc}")
        return 1
    return code


def _cmd_gated(operation: str, cfg: config.AppConfig, yes: bool, not_ready_msg: str) -> int:
    ok, msg = budget.check_yes_gate(operation, num_days=len(cfg.dates.dev_days), yes=yes)
    print(msg)
    if not ok:
        return 2
    print(not_ready_msg)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m crossword")
    parser.add_argument("--config", type=Path, default=config.DEFAULT_CONFIG_PATH)
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Validate puzzle JSON using starter/check_puzzle.py")
    p_check.add_argument("files", nargs="+")

    sub.add_parser("models", help="List available Groq models")

    p_ping = sub.add_parser("ping", help="Send a minimal cached ping to a Groq model")
    p_ping.add_argument("--role", choices=("creator", "creator-cheap", "player"), default="creator")
    p_ping.add_argument("--model", default=None)

    p_fetch = sub.add_parser("fetch", help="Fetch and cache IST-filtered news articles")
    p_fetch.add_argument("--days", nargs="*", default=None)
    p_fetch.add_argument("--max-per-topic", type=int, default=35)
    p_fetch.add_argument("--refresh", action="store_true")

    p_snap = sub.add_parser("snapshot", help="Snapshot one complete unseen IST day (no LLM, counts only)")
    p_snap.add_argument("day", help="IST date YYYY-MM-DD")
    p_snap.add_argument("--max-per-topic", type=int, default=35)

    p_dev = sub.add_parser("run-dev", help="Run 5 dev rounds (requires --yes)")
    p_dev.add_argument("--yes", action="store_true")
    p_dev.add_argument("--fresh", action="store_true", help="Never skip completed rounds")

    p_dev2 = sub.add_parser("run-dev-v2", help="Run 5 v2 dev rounds with adaptive help_level (requires --yes)")
    p_dev2.add_argument("--yes", action="store_true")
    p_dev2.add_argument("--fresh", action="store_true", help="Never skip completed rounds")

    p_dev3 = sub.add_parser("run-dev-v3", help="Run 5 v3 dev rounds with 4-cell anchor model (requires --yes)")
    p_dev3.add_argument("--yes", action="store_true")
    p_dev3.add_argument("--fresh", action="store_true", help="Stage cleanly and replace only if all rounds succeed")

    p_base = sub.add_parser("baseline", help="Run frozen baseline on dev days (requires --yes)")
    p_base.add_argument("--yes", action="store_true")
    p_base.add_argument("--fresh", action="store_true", help="Never skip completed rounds")

    p_build_v3 = sub.add_parser("build-v3-offline", help="Build creator_state/v3_offline from logged plays (no LLM calls)")
    p_build_v3.add_argument("--out-dir", type=Path, default=Path("creator_state/v3_offline"))

    p_final = sub.add_parser("run-final", help="Run 3 unseen complete final days using v2 round_5 (requires --yes)")
    p_final.add_argument("--yes", action="store_true")
    p_final.add_argument("--state-dir", type=Path, default=None, help="Creator state dir (default: creator_state/v2/round_5)")
    p_final.add_argument("--days", nargs="+", default=None, help="Override final dates YYYY-MM-DD (keeps final-1/2/3 numbering)")
    p_final.add_argument("--use-v1", action="store_true", help="Use v1 creator_state/round_5 instead of v2")
    p_final.add_argument("--use-v3", action="store_true", help="Use v3 creator_state/v3/round_5 instead of v2")

    p_held = sub.add_parser("compare-heldout", help="Compare round_0 vs round_5 on held-out 2026-12-30 (requires --yes)")
    p_held.add_argument("--day", default="2026-12-30")
    p_held.add_argument("--yes", action="store_true")

    p_held3 = sub.add_parser("compare-heldout-v3", help="Compare v3 round_0 vs round_5 on same pool for 2026-12-30 (requires --yes)")
    p_held3.add_argument("--day", default="2026-12-30")
    p_held3.add_argument("--yes", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else sys.argv[1:])

    if args.command == "check":
        return _cmd_check(args.files)

    cfg = config.load_config(args.config)
    if args.command == "models":
        return _cmd_models(cfg)
    if args.command == "ping":
        return _cmd_ping(cfg, role=args.role, model_override=args.model)
    if args.command == "fetch":
        return _cmd_fetch(cfg, days=args.days, max_per_topic=args.max_per_topic, refresh=args.refresh)
    if args.command == "snapshot":
        return _cmd_snapshot(cfg, day=args.day, max_per_topic=args.max_per_topic)
    if args.command == "run-dev":
        return _cmd_run_dev(cfg, yes=args.yes, fresh=args.fresh)
    if args.command == "run-dev-v2":
        return _cmd_run_dev_v2(cfg, yes=args.yes, fresh=args.fresh)
    if args.command == "run-dev-v3":
        return _cmd_run_dev_v3(cfg, yes=args.yes, fresh=args.fresh)
    if args.command == "baseline":
        return _cmd_baseline(cfg, yes=args.yes, fresh=args.fresh)
    if args.command == "build-v3-offline":
        return _cmd_build_v3_offline(out_dir=args.out_dir)
    if args.command == "run-final":
        return _cmd_run_final(cfg, yes=args.yes, state_dir=args.state_dir, use_v1=args.use_v1, use_v3=args.use_v3, days=args.days)
    if args.command == "compare-heldout":
        return _cmd_compare_heldout(cfg, yes=args.yes, day=args.day)
    if args.command == "compare-heldout-v3":
        return _cmd_compare_heldout_v3(cfg, yes=args.yes, day=args.day)
    return 1
