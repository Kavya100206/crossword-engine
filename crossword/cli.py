from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from crossword import budget, config, llm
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

    p_dev = sub.add_parser("run-dev", help="Run 5 dev rounds (requires --yes)")
    p_dev.add_argument("--yes", action="store_true")

    p_base = sub.add_parser("baseline", help="Run frozen baseline on dev days (requires --yes)")
    p_base.add_argument("--yes", action="store_true")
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
    if args.command == "run-dev":
        return _cmd_gated("run-dev", cfg, yes=args.yes, not_ready_msg="run-dev is implemented in F7.")
    if args.command == "baseline":
        return _cmd_gated("baseline", cfg, yes=args.yes, not_ready_msg="baseline is implemented in F5.")
    return 1
