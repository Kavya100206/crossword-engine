from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_COUNTERS_PATH = Path("logs/last_run_counters.json")

# Fallback estimates per day from docs/02_CONTEXT.md.
DOCS_02_DEFAULTS: dict[str, tuple[int, int]] = {
    "run-dev": (62_000, 42),
    "baseline": (46_000, 36),
    "run-final": (62_000, 42),
}


@dataclass(frozen=True)
class TokenEstimate:
    operation: str
    num_days: int
    tokens_per_day: int
    calls_per_day: int
    source: str

    @property
    def total_tokens(self) -> int:
        return self.num_days * self.tokens_per_day

    @property
    def total_calls(self) -> int:
        return self.num_days * self.calls_per_day


def estimate_tokens(
    operation: str,
    num_days: int,
    counters_path: Path = DEFAULT_COUNTERS_PATH,
) -> TokenEstimate:
    if counters_path.exists():
        data = json.loads(counters_path.read_text(encoding="utf-8"))
        if operation in data:
            entry = data[operation]
            return TokenEstimate(
                operation=operation,
                num_days=num_days,
                tokens_per_day=int(entry["tokens_per_day"]),
                calls_per_day=int(entry["calls_per_day"]),
                source=str(counters_path),
            )
    tokens_per_day, calls_per_day = DOCS_02_DEFAULTS.get(operation, (62_000, 42))
    return TokenEstimate(
        operation=operation,
        num_days=num_days,
        tokens_per_day=tokens_per_day,
        calls_per_day=calls_per_day,
        source="docs/02",
    )


def format_estimate(est: TokenEstimate) -> str:
    return (
        f"Estimated cost for {est.operation} ({est.num_days} days, source={est.source}): "
        f"~{est.total_calls} calls, ~{est.total_tokens:,} tokens "
        f"(~{est.tokens_per_day:,} tokens/day)."
    )


def check_yes_gate(
    operation: str,
    num_days: int,
    yes: bool,
    counters_path: Path = DEFAULT_COUNTERS_PATH,
) -> tuple[bool, str]:
    est = estimate_tokens(operation, num_days=num_days, counters_path=counters_path)
    msg = format_estimate(est)
    if not yes:
        return False, f"{msg}\nRe-run with --yes to proceed."
    return True, msg
