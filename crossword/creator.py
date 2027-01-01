from __future__ import annotations

from typing import Any, Sequence

from crossword import candidates, grid, model
from starter.check_puzzle import LIMIT


def _layout_score(
    layout: grid.Layout,
    by_answer: dict[str, candidates.WordCandidate],
    styles: dict[str, str],
    dm: model.DifficultyModel,
    seed: int,
    n_runs: int,
    recent_answers: set[str] | None = None,
) -> tuple[float, dict[str, dict[str, float]]]:
    info = [(w.topic, by_answer[w.answer].tier, styles.get(w.answer, "direct")) for w in layout.words]
    pred = model.predict_layout(info, dm, seed=seed, n_runs=n_runs)
    p_band_sum = sum(v["p_in_band"] for v in pred.values())
    # Secondary small bonuses so ties favor variety and interlocking grids.
    topics = {w.topic for w in layout.words}
    sources = {by_answer[w.answer].source_url for w in layout.words}
    recent_hits = len({w.answer for w in layout.words} & (recent_answers or set()))
    score = p_band_sum + 0.04 * len(topics) + 0.015 * len(sources) + 0.01 * layout.interlocks - 0.15 * recent_hits
    return score, pred


def choose_layout_and_styles(
    layouts: Sequence[grid.Layout],
    by_answer: dict[str, candidates.WordCandidate],
    dm: model.DifficultyModel,
    seed: int = 42,
    n_runs: int | None = None,
    recent_answers: set[str] | None = None,
) -> tuple[grid.Layout, dict[str, str], dict[str, dict[str, float]]]:
    """Pick the highest-scoring layout and greedily assign direct/indirect per word."""
    runs = n_runs if n_runs is not None else dm.policy.mc_runs
    # Use fewer MC samples during greedy inner search, full samples for final scoring.
    search_runs = min(runs, 150)

    best_score = float("-inf")
    best_lay: grid.Layout | None = None
    best_styles: dict[str, str] = {}
    best_pred: dict[str, dict[str, float]] = {}

    force_direct = dm.policy.help_level >= 1
    for idx, lay in enumerate(layouts):
        lay_seed = seed + idx * 17
        styles = {w.answer: "direct" for w in lay.words}
        cur_score, _ = _layout_score(lay, by_answer, styles, dm, lay_seed, search_runs, recent_answers)
        if not force_direct:
            # Single greedy coordinate pass over each word's clue style (v1 / help_level=0).
            for w in lay.words:
                alt = dict(styles)
                alt[w.answer] = "indirect"
                alt_score, _ = _layout_score(lay, by_answer, alt, dm, lay_seed, search_runs, recent_answers)
                if alt_score > cur_score:
                    styles = alt
                    cur_score = alt_score

        final_score, final_pred = _layout_score(lay, by_answer, styles, dm, lay_seed, runs, recent_answers)
        if final_score > best_score:
            best_score = final_score
            best_lay = lay
            best_styles = styles
            best_pred = final_pred

    if best_lay is None:
        raise ValueError("no candidate layouts provided")
    return best_lay, best_styles, best_pred


def assemble_puzzle(
    puzzle_id: str,
    news_date: str,
    layout: grid.Layout,
    clues: dict[str, str],
    styles: dict[str, str],
    by_answer: dict[str, candidates.WordCandidate],
    plays: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble puzzle JSON (dummy empty plays when plays=None so check_puzzle passes)."""
    words_out = []
    for w in layout.words:
        cand = by_answer[w.answer]
        words_out.append(
            {
                "id": w.id,
                "direction": w.direction,
                "row": w.row,
                "col": w.col,
                "answer": w.answer,
                "clue": clues[w.answer],
                "topic": w.topic,
                "source": {
                    "title": cand.source_title,
                    "url": cand.source_url,
                    "published_date": cand.published_date,
                },
            }
        )
    if plays is None:
        plays = [
            {"persona": persona, "attempts": [], "gave_up": False, "words_solved": 0}
            for persona in sorted(LIMIT)
        ]
    return {
        "puzzle_id": puzzle_id,
        "news_date": news_date,
        "grid": list(layout.grid),
        "words": words_out,
        "plays": plays,
    }


def puzzle_public(puzzle: dict[str, Any]) -> dict[str, Any]:
    """Public puzzle view for the player: NO answers, sources, topics, tiers, styles, or plays."""
    return {
        "puzzle_id": puzzle["puzzle_id"],
        "news_date": puzzle["news_date"],
        "grid_shape": [len(puzzle["grid"]), len(puzzle["grid"][0]) if puzzle["grid"] else 0],
        "words": [
            {
                "id": w["id"],
                "direction": w["direction"],
                "row": w["row"],
                "col": w["col"],
                "length": len(w["answer"]),
                "clue": w["clue"],
            }
            for w in puzzle["words"]
        ],
    }


def format_puzzle_plain_text(
    puzzle: dict[str, Any],
    pred: dict[str, dict[str, float]] | None = None,
    styles: dict[str, str] | None = None,
    tiers: dict[str, str] | None = None,
    play_details: dict[str, dict[str, Any]] | None = None,
) -> str:
    lines = [f"Puzzle: {puzzle['puzzle_id']} ({puzzle['news_date']})", "", "Grid:"]
    for row in puzzle["grid"]:
        lines.append("  " + " ".join(row))
    lines.extend(["", "Clues:"])
    for w in puzzle["words"]:
        tags = []
        if tiers and w["answer"] in tiers:
            tags.append(f"tier={tiers[w['answer']]}")
        if styles and w["answer"] in styles:
            tags.append(f"style={styles[w['answer']]}")
        tag_str = f" [{', '.join(tags)}]" if tags else ""
        lines.append(f"  {w['id']} ({w['direction']}, r{w['row']}c{w['col']}, {len(w['answer'])}) "
                     f"{w['topic']}{tag_str}: {w['clue']}  => {w['answer']}")
    lines.extend(["", "Sources:"])
    for w in puzzle["words"]:
        s = w["source"]
        lines.append(f"  {w['id']}: {s['title']} | {s['url']} | {s['published_date']}")
    if pred or play_details:
        lines.extend(["", "Persona Results:"])
        plays_by_p = {p["persona"]: p for p in puzzle.get("plays", [])}
        for persona in ("sports_fan", "entertainment_fan", "current_affairs_fan"):
            p_str = ""
            if pred and persona in pred:
                pr = pred[persona]
                p_str = f"pred={pr['mean_solves']:.2f} (P[5-6]={pr['p_in_band']:.2f}, giveup={pr['gave_up_rate']:.2f})"
            pl = plays_by_p.get(persona)
            a_str = f"actual={pl['words_solved']}/8 gave_up={pl['gave_up']}" if pl else ""
            lines.append(f"  {persona}: {p_str} | {a_str}")
            if play_details and persona in play_details:
                for step in play_details[persona].get("trace", []):
                    lines.append(
                        f"    - {step['word']}: pat={step.get('pattern', '')!r} guess={step['submitted']!r} "
                        f"(raw={step['raw_guess']!r}, conf={step['confidence']:.2f}) "
                        f"-> {'OK' if step['correct'] else 'MISS'}"
                    )
    return "\n".join(lines)
