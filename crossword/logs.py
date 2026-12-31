from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PERSONAS = ("sports_fan", "entertainment_fan", "current_affairs_fan")


def write_log(entries: list[dict[str, Any]], json_path: Path, md_path: Path, title: str) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        f"# {title}",
        "",
        "| Round | Date | Puzzle | spo | ent | ca | Sum |dist-5.5| In [5,6] | Gave up | Pred (spo/ent/ca) | Loops | Rej | Calls | Tokens |",
        "|---:|---|---|---:|---:|---:|---:|---:|---|---|---:|---:|---:|---:|",
    ]
    for e in entries:
        solves = e["solves"]
        pred = e["predicted"]
        gu = [p[:3] for p in PERSONAS if e["gave_up"].get(p)]
        gu_str = ",".join(gu) if gu else "none"
        lines.append(
            f"| {e['round']} | {e['news_date']} | {e['puzzle_id']} | "
            f"{solves['sports_fan']} | {solves['entertainment_fan']} | {solves['current_affairs_fan']} | "
            f"{e['total_dist_to_target']:.1f} | {e['personas_in_band']}/3 | {gu_str} | "
            f"{pred['sports_fan']:.2f}/{pred['entertainment_fan']:.2f}/{pred['current_affairs_fan']:.2f} | "
            f"{e['judge_loops']} | {e['judge_rejections']} | {e['live_calls']} | {e['total_tokens']} |"
        )
    if entries:
        tot_calls = sum(e["live_calls"] for e in entries)
        tot_toks = sum(e["total_tokens"] for e in entries)
        tot_in_band = sum(e["personas_in_band"] for e in entries)
        mean_dist = sum(e["total_dist_to_target"] for e in entries) / len(entries)
        lines.extend(
            [
                "",
                f"- Total rounds: {len(entries)}",
                f"- Total persona-rounds in [5,6]: **{tot_in_band}/{len(entries) * 3}**",
                f"- Mean total |solves - 5.5| per round: **{mean_dist:.2f}**",
                f"- Total live calls / tokens this log: **{tot_calls} / {tot_toks:,}**",
                f"- Player fingerprint: `{entries[0]['player_fingerprint']}`",
                f"- Code commit: `{entries[0].get('code_commit', 'unknown')}`",
            ]
        )
        # Composition summary & plain-words changes per round.
        lines.extend(["", "## Composition & Changes", ""])
        for e in entries:
            comp = e["composition"]
            delta_str = e.get("change_summary", "learning off (frozen round-0 state)")
            lines.append(
                f"- **R{e['round']} ({e['news_date']})**: {delta_str}  "
                f"Composition: topics={comp['topics']} tiers={comp['tiers']} styles={comp['styles']}."
            )
            deltas = e.get("cell_deltas") or {}
            if deltas:
                cell_line = ", ".join(
                    f"{k}: {v['before']:.2f}->{v['after']:.2f} (n={v['obs_added']}/{v['total_obs']})"
                    for k, v in sorted(deltas.items())
                )
                lines.append(f"  - Cells: {cell_line}")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
