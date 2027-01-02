from __future__ import annotations

import json
import random
import re
import shutil
import tempfile
import zlib
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from crossword import candidates, config, creator, grid, llm, logs, model, news, player
from starter.check_puzzle import LIMIT, check as check_puzzle

# Exact Phase 1 stopword list so anchor counts match Phase 1 verbatim.
ANCHOR_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "had",
    "was", "were", "are", "but", "not", "you", "your", "all", "can", "her",
    "his", "our", "out", "one", "two", "three", "who", "what", "when", "where",
    "which", "while", "will", "would", "could", "should", "about", "after",
    "before", "into", "over", "under", "then", "than", "them", "they", "their",
    "there", "here", "some", "more", "most", "such", "only", "also", "been",
    "being", "said", "says", "just", "like", "made", "make", "many", "much",
    "very", "well", "even", "still", "new", "now", "day", "year", "time",
    "its", "how", "why", "off", "yet", "won", "via", "per", "may",
    "first", "second", "third", "surname", "name",
}

ANCHOR_CELLS = ("own|low", "own|high", "other|low", "other|high")
MIN_PER_ANCHOR_LEVEL = 2
TOPIC_QUOTAS = {"sports": 3, "entertainment": 3, "current_affairs": 2}


def content_words(text: str, exclude_answer: str) -> set[str]:
    ans = exclude_answer.lower()
    toks = re.findall(r"[a-z]+", text.lower())
    return {t for t in toks if len(t) >= 3 and t not in ANCHOR_STOPWORDS and t != ans}


def anchor_info(clue: str, headline: str, answer: str) -> tuple[int, list[str]]:
    """Exact Phase 1 anchor count: shared content words between clue and source headline."""
    shared = sorted(content_words(clue, answer) & content_words(headline, answer))
    return len(shared), shared


def classify_anchor(count: int) -> str:
    if count <= 1:
        return "low"
    if count <= 3:
        return "high"
    return "too_high"


def max_consecutive_headline_words(clue: str, headline: str) -> int:
    """Longest contiguous run of words (case-insensitive alpha tokens) shared with headline."""
    c_toks = re.findall(r"[a-z0-9]+", clue.lower())
    h_toks = re.findall(r"[a-z0-9]+", headline.lower())
    if not c_toks or not h_toks:
        return 0
    best = 0
    for i in range(len(c_toks)):
        for j in range(len(h_toks)):
            k = 0
            while i + k < len(c_toks) and j + k < len(h_toks) and c_toks[i + k] == h_toks[j + k]:
                k += 1
            if k > best:
                best = k
    return best


def check_v3_clue(
    cand: candidates.WordCandidate,
    clue: str,
    forbidden_answers: Sequence[str],
    target_anchor: str | None = None,
) -> tuple[list[str], int]:
    """Run ALL Phase 3 checks + anchor bounds (reject 4+ shared words or >3 consecutive headline words)."""
    errs = candidates.check_clue(
        cand.answer,
        clue,
        forbidden_answers=forbidden_answers,
        is_person_name=cand.is_person_name,
        name_role=cand.name_role,
        strict_quality=True,
    )
    ans_u = cand.answer.upper()
    if ans_u in candidates.GENERIC_ANSWERS:
        errs.append(f"generic answer rejected: {ans_u}")
    if ans_u in candidates.TITLE_WORDS:
        errs.append(f"title word rejected as answer: {ans_u}")
    ac, shared = anchor_info(clue, cand.source_title, cand.answer)
    if ac >= 4:
        errs.append(f"clue shares {ac} anchor words (>=4) with headline: {','.join(shared)}")
    consec = max_consecutive_headline_words(clue, cand.source_title)
    if consec > 3:
        errs.append(f"clue copies {consec} consecutive words (>3) from headline")
    if target_anchor == "low" and ac > 1:
        errs.append(f"anchor mismatch: got {ac} shared words, need low (0-1)")
    elif target_anchor == "high" and not (2 <= ac <= 3):
        errs.append(f"anchor mismatch: got {ac} shared words, need high (2-3)")
    return errs, ac


@dataclass
class AnchorModel:
    """4-cell neutral Beta(2,2) model: (own|other) x anchor (low 0-1 | high 2-3)."""

    cells: dict[str, model.BetaCell]
    obs_counts: dict[str, int] = field(default_factory=dict)
    version: int = 0
    band: tuple[int, int] = model.DEFAULT_BAND
    target: float = model.DEFAULT_TARGET
    mc_runs: int = 300
    min_low: int = MIN_PER_ANCHOR_LEVEL

    def __post_init__(self) -> None:
        for k in ANCHOR_CELLS:
            self.obs_counts.setdefault(k, 0)

    @staticmethod
    def cell_key(persona: str, topic: str, anchor_level: str) -> str:
        exp = "own" if model.PERSONA_TOPIC.get(persona) == topic else "other"
        lvl = "high" if anchor_level == "high" else "low"
        return f"{exp}|{lvl}"

    def prob_for_persona(self, persona: str, topic: str, anchor_level: str) -> float:
        return self.cells[self.cell_key(persona, topic, anchor_level)].mean

    def copy(self) -> "AnchorModel":
        return AnchorModel(
            cells={k: model.BetaCell(v.alpha, v.beta) for k, v in self.cells.items()},
            obs_counts=dict(self.obs_counts),
            version=self.version,
            band=self.band,
            target=self.target,
            mc_runs=self.mc_runs,
            min_low=self.min_low,
        )

    def means(self) -> dict[str, float]:
        return {k: round(self.cells[k].mean, 4) for k in ANCHOR_CELLS}

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "model_type": "v3_anchor_4cell",
            "band": list(self.band),
            "target": self.target,
            "mc_runs": self.mc_runs,
            "min_low": self.min_low,
            "cells": {k: asdict(self.cells[k]) for k in ANCHOR_CELLS},
            "obs_counts": {k: int(self.obs_counts.get(k, 0)) for k in ANCHOR_CELLS},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AnchorModel":
        cells = {k: model.BetaCell(alpha=float(v["alpha"]), beta=float(v["beta"])) for k, v in data["cells"].items()}
        obs = {k: int(data.get("obs_counts", {}).get(k, 0)) for k in ANCHOR_CELLS}
        b = data.get("band", list(model.DEFAULT_BAND))
        return cls(
            cells=cells,
            obs_counts=obs,
            version=int(data.get("version", 0)),
            band=(int(b[0]), int(b[1])),
            target=float(data.get("target", model.DEFAULT_TARGET)),
            mc_runs=int(data.get("mc_runs", 300)),
            min_low=int(data.get("min_low", MIN_PER_ANCHOR_LEVEL)),
        )

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "anchor_model.json").write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, directory: Path) -> "AnchorModel":
        return cls.from_dict(json.loads((directory / "anchor_model.json").read_text(encoding="utf-8")))


def default_anchor_model(version: int = 0) -> AnchorModel:
    """All 4 cells start at neutral Beta(2,2) (mean 0.50); no warm start."""
    return AnchorModel(
        cells={k: model.BetaCell(2.0, 2.0) for k in ANCHOR_CELLS},
        obs_counts={k: 0 for k in ANCHOR_CELLS},
        version=version,
    )


def predict_anchor_layout(
    words_info: Sequence[tuple[str, str]],  # (topic, "low"|"high")
    am: AnchorModel,
    seed: int = 42,
    n_runs: int | None = None,
) -> dict[str, dict[str, float]]:
    runs = n_runs if n_runs is not None else am.mc_runs
    out: dict[str, dict[str, float]] = {}
    for persona, limit in sorted(LIMIT.items()):
        probs = [am.prob_for_persona(persona, topic, lvl) for topic, lvl in words_info]
        out[persona] = model.simulate_persona(
            probs,
            limit=limit,
            seed=seed + zlib.crc32(persona.encode("utf-8")) % 997,
            n_runs=runs,
            band=am.band,
        )
    return out


BALANCE_TIE_TOL = 0.05


def choose_layout_and_anchors(
    layouts: Sequence[grid.Layout],
    by_answer: dict[str, candidates.WordCandidate],
    am: AnchorModel,
    seed: int = 42,
    recent_answers: set[str] | None = None,
    tie_tol: float = BALANCE_TIE_TOL,
) -> tuple[grid.Layout, dict[str, str], dict[str, dict[str, float]]]:
    """Pick layout and high/low mix closest to 5.5 per persona (min 2 low/high; ties -> 4/4)."""
    layout_winners: list[tuple[float, float, int, grid.Layout, dict[str, str], dict[str, dict[str, float]]]] = []
    rng = random.Random(seed)

    for idx, lay in enumerate(layouts):
        lay_seed = seed + idx * 17
        topics = {w.topic for w in lay.words}
        sources = {by_answer[w.answer].source_url for w in lay.words}
        recent_hits = len({w.answer for w in lay.words} & (recent_answers or set()))
        penalty = 0.25 * recent_hits - 0.04 * len(topics) - 0.015 * len(sources) - 0.01 * lay.interlocks
        half = len(lay.words) / 2.0

        # Evaluate allowed counts of high-anchor clues: min_high=2, min_low=am.min_low (2 live, 1 v3_offline).
        word_indices = list(range(len(lay.words)))
        lay_candidates: list[tuple[float, float, int, dict[str, str], dict[str, dict[str, float]]]] = []
        order = 0
        max_high = len(lay.words) - am.min_low
        for n_high in range(MIN_PER_ANCHOR_LEVEL, max_high + 1):
            # Sample balanced assignments across topics deterministically.
            high_set_candidates = [word_indices[:n_high], word_indices[-n_high:]]
            for _ in range(2):
                high_set_candidates.append(sorted(rng.sample(word_indices, n_high)))
            bal_dist = abs(n_high - half)
            for hi in high_set_candidates:
                hi_s = set(hi)
                anchors = {w.answer: ("high" if wi in hi_s else "low") for wi, w in enumerate(lay.words)}
                info = [(w.topic, anchors[w.answer]) for w in lay.words]
                pred = predict_anchor_layout(info, am, seed=lay_seed, n_runs=am.mc_runs)
                dist = sum(abs(v["mean_solves"] - am.target) for v in pred.values())
                obj = dist + penalty
                lay_candidates.append((obj, bal_dist, order, anchors, pred))
                order += 1

        # Within this layout (shared CRN seed), pick near-ties closest to 4 low / 4 high.
        min_lay_obj = min(c[0] for c in lay_candidates)
        near_lay = [c for c in lay_candidates if c[0] <= min_lay_obj + tie_tol]
        w_obj, w_bal, _, w_anchors, w_pred = min(near_lay, key=lambda c: (c[1], c[0], c[2]))
        layout_winners.append((w_obj, w_bal, idx, lay, w_anchors, w_pred))

    if not layout_winners:
        raise ValueError("no candidate layouts provided")
    min_obj = min(c[0] for c in layout_winners)
    near_best = [c for c in layout_winners if c[0] <= min_obj + tie_tol]
    _, _, _, best_lay, best_anchors, best_pred = min(near_best, key=lambda c: (c[1], c[0], c[2]))
    return best_lay, best_anchors, best_pred


def update_anchor_model(
    am: AnchorModel,
    puzzle: dict[str, Any],
    word_anchors: dict[str, str],  # answer -> "low"|"high"
    pred: dict[str, float] | None = None,
    requested_mix: dict[str, int] | None = None,
    actual_mix: dict[str, int] | None = None,
) -> tuple[AnchorModel, dict[str, Any]]:
    """Update the 4 Beta cells from attempted outcomes only (censoring unattempted words)."""
    updated = am.copy()
    updated.version = am.version + 1
    before_means = am.means()

    words_by_id = {w["id"]: w for w in puzzle["words"]}
    obs_added = {k: 0 for k in ANCHOR_CELLS}
    censored_count = 0
    solves: dict[str, int] = {}

    for play in puzzle.get("plays", []):
        persona = play["persona"]
        if persona not in LIMIT:
            continue
        solves[persona] = int(play["words_solved"])
        attempted: set[str] = set()
        for att in play.get("attempts", []):
            wid = att["word"]
            w = words_by_id[wid]
            ans = w["answer"]
            lvl = word_anchors.get(ans, "low")
            ckey = AnchorModel.cell_key(persona, w["topic"], lvl)
            solved = att["guess"] == ans
            updated.cells[ckey].update(solved)
            updated.obs_counts[ckey] = updated.obs_counts.get(ckey, 0) + 1
            obs_added[ckey] = obs_added.get(ckey, 0) + 1
            attempted.add(wid)
        censored_count += max(0, len(words_by_id) - len(attempted))

    after_means = updated.means()
    deltas = {
        k: {
            "before": before_means[k],
            "after": after_means[k],
            "delta": round(after_means[k] - before_means[k], 4),
            "obs_added": obs_added[k],
            "total_obs": updated.obs_counts[k],
        }
        for k in ANCHOR_CELLS
    }
    cal_err = {p: round(solves[p] - pred[p], 3) for p in solves if pred and p in pred}

    # Plain-English reason explaining what changed and why.
    mean_s = sum(solves.values()) / len(solves) if solves else 0.0
    if mean_s < am.band[0]:
        steer = "Below target 5-6, so next round favors more high-anchor clues (min 2 low kept)."
    elif mean_s > am.band[1]:
        steer = "Above target 5-6, so next round favors more low-anchor clues (min 2 high kept)."
    else:
        steer = "Mean solves landed in target 5-6; next round keeps balanced steering."
    top_k = max(ANCHOR_CELLS, key=lambda k: abs(deltas[k]["delta"]))
    tv = deltas[top_k]
    dir_word = "up" if tv["delta"] >= 0 else "down"
    mix_note = ""
    if requested_mix and actual_mix:
        mix_note = f" Mix requested={requested_mix}, actual={actual_mix}."
    reason = (
        f"Mean solves {mean_s:.2f}/8 "
        f"(spo={solves.get('sports_fan', 0)}, ent={solves.get('entertainment_fan', 0)}, ca={solves.get('current_affairs_fan', 0)}). "
        f"Largest shift: {top_k} moved {dir_word} {tv['before']:.2f}->{tv['after']:.2f} (n=+{tv['obs_added']}/{tv['total_obs']}); "
        f"{censored_count} censored. {steer}{mix_note}"
    )
    return updated, {
        "before_means": before_means,
        "after_means": after_means,
        "cell_deltas": deltas,
        "calibration_error": cal_err,
        "censored_count": censored_count,
        "plain_reason": reason,
    }


# Vague/filler headline words avoided when picking required anchor hints.
VAGUE_ANCHOR_WORDS = {
    "pleasant", "morning", "evening", "afternoon", "night", "across", "millions",
    "million", "billion", "billions", "thousand", "thousands", "hundred", "hundreds",
    "week", "weeks", "month", "months", "years", "days", "times", "hours", "minutes",
    "report", "reports", "story", "stories", "video", "watch", "news", "update",
    "last", "next", "back", "ahead", "amid", "despite", "against", "around",
    "between", "through", "during", "without", "within", "among", "near", "inside",
    "outside", "big", "huge", "major", "minor", "small", "large", "great", "good",
    "best", "worst", "top", "high", "low", "early", "late", "full", "half", "part",
    "several", "various", "others", "another", "every", "either", "neither", "told",
    "calls", "called", "takes", "taken", "gets", "got", "goes", "gone", "comes",
    "came", "keeps", "kept", "sees", "seen", "gives", "given", "turns", "turned",
    "shows", "shown", "sets", "puts", "hits", "wins", "loses", "beats", "heads",
    "leads", "left", "right", "open", "close", "already", "again", "always", "never",
    "often", "soon", "later", "long", "short", "today", "yesterday", "tomorrow",
    "latest", "current", "reveal", "reveals", "revealed", "says", "said", "shares",
}


def pick_headline_anchor_words(
    cand: candidates.WordCandidate,
    k: int = 2,
    forbidden_answers: Sequence[str] = (),
) -> list[str]:
    """Pick up to k distinctive content words from the headline.

    Never picks the clue's answer or any other answer in the current grid.
    Prefers proper names and distinctive nouns present in the body passage over vague words.
    Returns fewer than k (1 or 0) if not enough good words exist.
    """
    banned = {cand.answer.lower()} | {a.lower() for a in forbidden_answers if a}
    pass_low = set(re.findall(r"[a-z]+", cand.passage.lower()))
    seen: set[str] = set()
    scored: list[tuple[int, int, int, int, str]] = []
    for pos, raw in enumerate(re.findall(r"[A-Za-z]+", cand.source_title)):
        low = raw.lower()
        if (
            len(low) < 3
            or low in ANCHOR_STOPWORDS
            or low in VAGUE_ANCHOR_WORDS
            or low in seen
            or any(b in low or low in b for b in banned)
        ):
            continue
        seen.add(low)
        in_passage = 0 if low in pass_low else 1
        # Prefer names/acronyms (capitalized mid-headline or all-caps) over common words.
        is_name = 0 if ((pos > 0 and raw[0].isupper()) or (raw.isupper() and len(raw) >= 3)) else 1
        scored.append((in_passage, is_name, -len(low), pos, raw))
    scored.sort()
    return [tok for _, _, _, _, tok in scored[:k]]


def build_v3_clue_prompt(
    chunk: Sequence[tuple[candidates.WordCandidate, str, str]],  # (cand, target_anchor, feedback)
    forbidden_answers: Sequence[str] = (),
) -> str:
    items_text = []
    for cand, target_anchor, feedback in chunk:
        role_tag = f" (role={cand.name_role})" if cand.name_role else ""
        fb_tag = f"\n  retry_feedback: {feedback}" if feedback else ""
        if target_anchor == "high":
            req_words = pick_headline_anchor_words(cand, k=2, forbidden_answers=forbidden_answers)
            if len(req_words) >= 2:
                anchor_line = f"  required_headline_words (MUST include both verbatim, never any grid answer): {', '.join(req_words)}"
            elif len(req_words) == 1:
                anchor_line = f"  required_headline_words (include if natural, never any grid answer): {req_words[0]}"
            else:
                anchor_line = "  required_headline_words: (none available; write a normal clue)"
        else:
            avoid_words = pick_headline_anchor_words(cand, k=6, forbidden_answers=forbidden_answers)
            avoid_str = ", ".join(avoid_words) if avoid_words else "(none)"
            anchor_line = f"  avoid_headline_words (do NOT use these): {avoid_str}"
        items_text.append(
            f"- answer: {cand.answer} | len: {len(cand.answer)} | target_anchor: {target_anchor} | "
            f"person_name: {'yes' if cand.is_person_name else 'no'}{role_tag}\n"
            f"  headline: {cand.source_title}\n"
            f"{anchor_line}\n"
            f"  passage: {cand.passage}{fb_tag}"
        )
    return (
        "Write ONE natural, concise crossword clue per answer below using the given body passage.\n"
        "Anchor rules:\n"
        "- target_anchor=high: naturally include the listed required_headline_words verbatim (if 1 or none listed, that is fine); never include any grid answer.\n"
        "- target_anchor=low: avoid_headline_words so the clue shares 0-1 content words with the headline.\n"
        "- NEVER share 4 or more content words with the headline.\n"
        "- NEVER copy more than 3 consecutive words from the headline.\n"
        "Quality rules:\n"
        "- Read like a natural crossword clue, NOT a copied headline.\n"
        "- 20 to 110 characters, plain ASCII punctuation.\n"
        "- Do NOT include the answer letters consecutively anywhere in the clue.\n"
        "- NEVER use the words: passage, narrator, mentioned, now, latest, current, new, today, yesterday, tomorrow.\n"
        "- If person_name is yes, include the exact words 'first name' or 'surname' matching role.\n"
        "- Do NOT add any detail, location, adjective, or cause that the passage does not explicitly state.\n"
        'Return ONLY valid JSON: {"clues": [{"answer": "WORD", "clue": "..."}]}\n\n'
        + "\n".join(items_text)
    )


def generate_v3_clues(
    reqs: Sequence[tuple[candidates.WordCandidate, str, str]],
    client: llm.GroqClient,
    model_name: str,
    batch_size: int = 6,
    pace: bool = True,
    forbidden_answers: Sequence[str] = (),
) -> dict[str, str]:
    out: dict[str, str] = {}
    for start in range(0, len(reqs), batch_size):
        chunk = reqs[start : start + batch_size]
        expected = [c.answer for c, _, _ in chunk]
        prompt = build_v3_clue_prompt(chunk, forbidden_answers=forbidden_answers)
        parsed, res = client.chat_json(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            validator=lambda d, exp=expected: candidates._validate_clues_response(d, exp),
            temperature=0.0,
            max_tokens=1600,
            extra_params=candidates._model_extra_params(model_name),
        )
        out.update(parsed)
        if pace:
            candidates._pace_after_live_call(res)
    return out


@dataclass(frozen=True)
class V3VerifiedResult:
    layout: grid.Layout
    clues: dict[str, str]
    requested_anchors: dict[str, str]
    actual_anchors: dict[str, str]
    anchor_counts: dict[str, int]
    judge_results: dict[str, candidates.JudgeResult]
    loops_used: int
    swaps: int
    rejected_events: list[dict[str, str]]
    predicted: dict[str, dict[str, float]]


def build_verified_v3_layout(
    pool: Sequence[candidates.WordCandidate],
    am: AnchorModel,
    clue_fn: Callable[[list[tuple[candidates.WordCandidate, str, str]]], dict[str, str]],
    judge_fn: Callable[[list[tuple[candidates.WordCandidate, str]]], dict[str, candidates.JudgeResult]],
    seed: int = 42,
    recent_answers: set[str] | None = None,
    max_loops: int = 4,
    extra_loops: int = 3,
    enforce_anchor_target: bool = False,
    clue_answers_ref: list[str] | None = None,
) -> V3VerifiedResult:
    """Build v3 layout keeping all quality & judge checks; missing anchor target never retries/swaps by default."""
    filtered = [
        c for c in pool
        if c.answer not in candidates.GENERIC_ANSWERS and c.answer not in candidates.TITLE_WORDS
    ]
    by_answer = {c.answer: c for c in filtered}
    banned: set[str] = set()
    verified: dict[str, tuple[str, int, str, candidates.JudgeResult]] = {}  # ans -> (clue, count, level, jr)
    rejected_events: list[dict[str, str]] = []
    swaps = 0
    total_limit = max_loops + extra_loops

    for loop_idx in range(1, total_limit + 1):
        # Anchor target is advisory by default (missing it logs req vs actual, never retries/swaps).
        relax_anchor_target = (not enforce_anchor_target) or (loop_idx > max_loops + 1)
        grid_pool = [c.to_grid_candidate() for c in filtered if c.answer not in banned]
        lays = grid.build_layouts(
            grid_pool,
            k=15,
            seed=seed + loop_idx * 37,
            banned=banned,
            preferred=set(verified.keys()),
            topic_quotas=TOPIC_QUOTAS,
            time_limit_s=3.0,
        )
        if not lays:
            lays = grid.build_layouts(
                grid_pool,
                k=15,
                seed=seed + loop_idx * 37,
                banned=banned,
                preferred=set(verified.keys()),
                topic_quotas=None,
                time_limit_s=3.0,
            )
        if not lays:
            break

        chosen, req_anchors, pred = choose_layout_and_anchors(
            lays, by_answer, am, seed=seed + loop_idx * 17, recent_answers=recent_answers
        )
        answers = [w.answer for w in chosen.words]
        if clue_answers_ref is not None:
            clue_answers_ref[:] = answers

        # Clue words not yet verified for this layout (or violating new layout cross-answer check).
        need_clue: list[tuple[candidates.WordCandidate, str, str]] = []
        for w in chosen.words:
            cand = by_answer[w.answer]
            want = req_anchors[w.answer]
            prev = verified.get(w.answer)
            if prev is not None:
                prev_clue, prev_ac, prev_lvl, _ = prev
                p_errs, _ = check_v3_clue(
                    cand,
                    prev_clue,
                    forbidden_answers=answers,
                    target_anchor=None if relax_anchor_target else want,
                )
                if not p_errs:
                    continue
            need_clue.append((cand, want, ""))

        accepted_clues: dict[str, tuple[str, int]] = {}
        failed_det: list[tuple[candidates.WordCandidate, str, str]] = []
        if need_clue:
            raw_clues = clue_fn(need_clue)
            for cand, want, _ in need_clue:
                clue = raw_clues.get(cand.answer, "")
                errs, ac = check_v3_clue(
                    cand,
                    clue,
                    forbidden_answers=answers,
                    target_anchor=None if relax_anchor_target else want,
                )
                if errs:
                    failed_det.append((cand, want, "; ".join(errs)))
                else:
                    accepted_clues[cand.answer] = (clue, ac)

        # Retry once ONLY for failed words with explicit feedback.
        if failed_det:
            retry_clues = clue_fn(failed_det)
            for cand, want, _ in failed_det:
                clue = retry_clues.get(cand.answer, "")
                errs, ac = check_v3_clue(
                    cand,
                    clue,
                    forbidden_answers=answers,
                    target_anchor=None if relax_anchor_target else want,
                )
                if errs:
                    banned.add(cand.answer)
                    verified.pop(cand.answer, None)
                    swaps += 1
                    rejected_events.append(
                        {"loop": str(loop_idx), "answer": cand.answer, "stage": "clue_or_anchor", "reason": "; ".join(errs)}
                    )
                else:
                    accepted_clues[cand.answer] = (clue, ac)

        to_judge = [(by_answer[a], cl) for a, (cl, _) in accepted_clues.items()]
        judge_failed = False
        if to_judge:
            jres = judge_fn(to_judge)
            for cand, clue in to_judge:
                jr = jres[cand.answer]
                if jr.passed:
                    _, ac = accepted_clues[cand.answer]
                    verified[cand.answer] = (clue, ac, classify_anchor(ac), jr)
                else:
                    banned.add(cand.answer)
                    verified.pop(cand.answer, None)
                    swaps += 1
                    rejected_events.append(
                        {"loop": str(loop_idx), "answer": cand.answer, "stage": "judge", "reason": jr.reason}
                    )
                    judge_failed = True

        det_swap_happened = any(ev["loop"] == str(loop_idx) and ev["stage"] == "clue_or_anchor" for ev in rejected_events)
        if not det_swap_happened and not judge_failed and all(a in verified for a in answers):
            return V3VerifiedResult(
                layout=chosen,
                clues={a: verified[a][0] for a in answers},
                requested_anchors=req_anchors,
                actual_anchors={a: verified[a][2] for a in answers},
                anchor_counts={a: verified[a][1] for a in answers},
                judge_results={a: verified[a][3] for a in answers},
                loops_used=loop_idx,
                swaps=swaps,
                rejected_events=rejected_events,
                predicted=pred,
            )

    # Final safety fallback: build strictly from already-passed words only (never ship unjudged/rejected!).
    ver_pool = [by_answer[a].to_grid_candidate() for a in verified if a in by_answer and a not in banned]
    if len(ver_pool) >= 8:
        lays = grid.build_layouts(ver_pool, k=10, seed=seed + 999, topic_quotas=None, time_limit_s=3.0)
        if lays:
            chosen, req_anchors, pred = choose_layout_and_anchors(lays, by_answer, am, seed=seed + 999, recent_answers=recent_answers)
            answers = [w.answer for w in chosen.words]
            if all(not check_v3_clue(by_answer[a], verified[a][0], forbidden_answers=answers, target_anchor=None)[0] for a in answers):
                return V3VerifiedResult(
                    layout=chosen,
                    clues={a: verified[a][0] for a in answers},
                    requested_anchors=req_anchors,
                    actual_anchors={a: verified[a][2] for a in answers},
                    anchor_counts={a: verified[a][1] for a in answers},
                    judge_results={a: verified[a][3] for a in answers},
                    loops_used=total_limit,
                    swaps=swaps,
                    rejected_events=rejected_events,
                    predicted=pred,
                )

    raise RuntimeError(f"v3 could not assemble an all-verified layout (verified={len(verified)}, banned={len(banned)})")


def write_v3_log(entries: list[dict[str, Any]], json_path: Path, md_path: Path, title: str) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        f"# {title}",
        "",
        "| Round | Date | Puzzle | spo | ent | ca | Sum \\|dist-5.5\\| | In [5,6] | Gave up | Req mix (L/H) | Actual mix (L/H) | Loops | Swaps | Calls | Tokens |",
        "|---:|---|---|---:|---:|---:|---:|---:|---|---|---|---:|---:|---:|---:|",
    ]
    for e in entries:
        s = e["solves"]
        gu = ",".join(p[:3] for p in logs.PERSONAS if e["gave_up"].get(p)) or "none"
        rm = e["requested_mix"]
        am_x = e["actual_mix"]
        lines.append(
            f"| {e['round']} | {e['news_date']} | {e['puzzle_id']} | "
            f"{s['sports_fan']} | {s['entertainment_fan']} | {s['current_affairs_fan']} | "
            f"{e['total_dist_to_target']:.1f} | {e['personas_in_band']}/3 | {gu} | "
            f"{rm.get('low', 0)}/{rm.get('high', 0)} | {am_x.get('low', 0)}/{am_x.get('high', 0)} | "
            f"{e['judge_loops']} | {e['swaps']} | {e['live_calls']} | {e['total_tokens']} |"
        )
    if entries:
        tot_ib = sum(e["personas_in_band"] for e in entries)
        mean_d = sum(e["total_dist_to_target"] for e in entries) / len(entries)
        lines.extend(
            [
                "",
                f"- Total persona-rounds in [5,6]: **{tot_ib}/{len(entries) * 3}**",
                f"- Mean sum |solves - 5.5| per round: **{mean_d:.2f}**",
                f"- Player fingerprint: `{entries[0]['player_fingerprint']}`",
                f"- Code commit: `{entries[0].get('code_commit', 'unknown')}`",
                "",
                "## Cell estimates (before -> after) & plain-English reasons",
                "",
            ]
        )
        for e in entries:
            lines.append(f"- **R{e['round']} ({e['news_date']})**: {e['plain_reason']}")
            if e.get("before_means") and e.get("after_means"):
                c_line = ", ".join(
                    f"{k}: {e['before_means'][k]:.2f}->{e['after_means'][k]:.2f}"
                    for k in ANCHOR_CELLS
                )
                lines.append(f"  - Cells: {c_line}")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _stage_and_promote(target_dir: Path, staged_dir: Path, files_to_swap: list[tuple[Path, Path]]) -> None:
    """Promote staged outputs into committed locations only after the entire run succeeds."""
    if staged_dir.exists():
        if target_dir.exists():
            shutil.rmtree(target_dir)
        shutil.move(str(staged_dir), str(target_dir))
    for staged_file, final_file in files_to_swap:
        if staged_file.exists():
            final_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(staged_file), str(final_file))


def _run_one_v3_puzzle(
    puzzle_id: str,
    day: str,
    arts: Sequence[news.Article],
    pool: Sequence[candidates.WordCandidate],
    am: AnchorModel,
    cfg: config.AppConfig,
    llm_client: llm.GroqClient,
    seed: int,
    recent_answers: set[str],
    fp: str,
    commit_hash: str,
) -> tuple[dict[str, Any], V3VerifiedResult, dict[str, Any]]:
    from crossword import loop

    pool = loop._enrich_pool_roles(list(pool), arts)
    by_ans = {c.answer: c for c in pool}
    before_calls = llm_client.stats.live_calls
    before_toks = llm_client.stats.total_tokens

    grid_answers_ref: list[str] = []
    verified = build_verified_v3_layout(
        pool=pool,
        am=am,
        clue_fn=lambda reqs: generate_v3_clues(
            reqs,
            client=llm_client,
            model_name=cfg.llm.creator_model,
            batch_size=6,
            pace=True,
            forbidden_answers=grid_answers_ref,
        ),
        judge_fn=lambda items: candidates.judge_clues(items, client=llm_client, model=cfg.llm.creator_model, pace=True),
        seed=seed,
        recent_answers=recent_answers,
        clue_answers_ref=grid_answers_ref,
    )
    puzzle = creator.assemble_puzzle(
        puzzle_id=puzzle_id,
        news_date=day,
        layout=verified.layout,
        clues=verified.clues,
        styles=verified.actual_anchors,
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
        raise RuntimeError(f"v3 puzzle {puzzle_id} ({day}) failed checker: {errs}")

    solves = {p["persona"]: int(p["words_solved"]) for p in plays}
    gave_up = {p["persona"]: bool(p["gave_up"]) for p in plays}
    total_dist = sum(abs(solves[p] - cfg.target_center) for p in logs.PERSONAS)
    in_band = sum(1 for p in logs.PERSONAS if cfg.target_band[0] <= solves[p] <= cfg.target_band[1])
    req_mix = dict(sorted(Counter(verified.requested_anchors.values()).items()))
    act_mix = dict(sorted(Counter(verified.actual_anchors.values()).items()))
    meta = {
        "puzzle_id": puzzle_id,
        "news_date": day,
        "solves": solves,
        "gave_up": gave_up,
        "total_dist_to_target": round(total_dist, 3),
        "personas_in_band": in_band,
        "predicted": {p: round(verified.predicted[p]["mean_solves"], 3) for p in logs.PERSONAS},
        "requested_mix": req_mix,
        "actual_mix": act_mix,
        "requested_anchors": dict(verified.requested_anchors),
        "actual_anchors": dict(verified.actual_anchors),
        "anchor_counts": dict(verified.anchor_counts),
        "judge_loops": verified.loops_used,
        "swaps": verified.swaps,
        "judge_rejections": len(verified.rejected_events),
        "player_fingerprint": fp,
        "code_commit": commit_hash,
        "live_calls": llm_client.stats.live_calls - before_calls,
        "total_tokens": llm_client.stats.total_tokens - before_toks,
    }
    return puzzle, verified, meta


def run_dev_v3(
    cfg: config.AppConfig,
    days: Sequence[str] | None = None,
    state_root: Path = Path("creator_state/v3"),
    out_dir: Path = Path("logs/dev_v3"),
    log_json_path: Path = Path("logs/improvement_log_v3.json"),
    log_md_path: Path = Path("logs/improvement_log_v3.md"),
    pools_dir: Path = Path("data/pools"),
    articles_dir: Path = Path("data/articles"),
    seen_days_path: Path = news.DEFAULT_SEEN_DAYS_PATH,
    client: llm.GroqClient | None = None,
    fresh: bool = False,
) -> tuple[int, list[dict[str, Any]]]:
    """Run all 5 v3 rounds atomically (failed --fresh never overwrites committed logs)."""
    from crossword import loop

    fp = loop.verify_frozen_player(cfg)
    commit_hash = loop.current_code_commit()
    target_days = list(days or cfg.dates.dev_days)
    llm_client = client or llm.GroqClient(
        cache_dir=cfg.llm.cache_dir,
        base_url=cfg.llm.base_url,
        timeout_s=cfg.llm.timeout_s,
        max_retries=cfg.llm.max_retries,
    )

    if fresh:
        work_root = Path(tempfile.mkdtemp(prefix="v3_fresh_"))
        work_out = work_root / "out"
        work_state = work_root / "state"
        work_json = work_root / "log.json"
        work_md = work_root / "log.md"
    else:
        work_root = None
        work_out = out_dir
        work_state = state_root
        work_json = log_json_path
        work_md = log_md_path

    try:
        work_out.mkdir(parents=True, exist_ok=True)
        work_state.mkdir(parents=True, exist_ok=True)
        am = default_anchor_model(version=0)
        am.save(work_state / "round_0")

        existing: dict[int, dict[str, Any]] = {}
        if not fresh and work_json.exists():
            for e in json.loads(work_json.read_text(encoding="utf-8")):
                existing[int(e["round"])] = e

        entries: list[dict[str, Any]] = []
        recent_answers: set[str] = set()

        for round_idx, day in enumerate(target_days, start=1):
            p_path = work_out / f"round_{round_idx}.json"
            if not fresh and p_path.exists() and round_idx in existing:
                saved = json.loads(p_path.read_text(encoding="utf-8"))
                if not check_puzzle(saved):
                    entries.append(existing[round_idx])
                    recent_answers.update(w["answer"] for w in saved["words"])
                    nxt = work_state / f"round_{round_idx}"
                    if (nxt / "anchor_model.json").exists():
                        am = AnchorModel.load(nxt)
                    continue

            arts = news.filter_usable(news.load_articles_file(articles_dir / f"{day}.json"), day, min_words=cfg.min_article_words)
            pool = loop._load_or_build_pool(day, arts, cfg, llm_client, pools_dir)
            puzzle, verified, meta = _run_one_v3_puzzle(
                puzzle_id=f"dev-v3-{round_idx}",
                day=day,
                arts=arts,
                pool=pool,
                am=am,
                cfg=cfg,
                llm_client=llm_client,
                seed=cfg.seed + round_idx * 101,
                recent_answers=recent_answers,
                fp=fp,
                commit_hash=commit_hash,
            )
            am, upd = update_anchor_model(
                am,
                puzzle,
                word_anchors=verified.actual_anchors,
                pred=meta["predicted"],
                requested_mix=meta["requested_mix"],
                actual_mix=meta["actual_mix"],
            )
            am.save(work_state / f"round_{am.version}")
            p_path.write_text(json.dumps(puzzle, indent=2, ensure_ascii=False), encoding="utf-8")
            if not fresh:
                news.mark_day_seen(day, reason="dev-v3", path=seen_days_path)

            entry = {
                "round": round_idx,
                **meta,
                "before_means": upd["before_means"],
                "after_means": upd["after_means"],
                "cell_deltas": upd["cell_deltas"],
                "calibration_error": upd["calibration_error"],
                "censored_count": upd["censored_count"],
                "plain_reason": upd["plain_reason"],
            }
            entries.append(entry)
            recent_answers.update(w["answer"] for w in puzzle["words"])
            write_v3_log(entries, work_json, work_md, title="Improvement Log v3 (4-cell anchor, Beta(2,2) neutral start)")
            print(
                f"V3 R{round_idx} {day} PASS | spo={meta['solves']['sports_fan']} "
                f"ent={meta['solves']['entertainment_fan']} ca={meta['solves']['current_affairs_fan']} | "
                f"in_band={meta['personas_in_band']}/3 | mix={meta['actual_mix']} | "
                f"calls={meta['live_calls']} tok={meta['total_tokens']}"
            )

        if fresh:
            # Promote ONLY after ALL rounds succeeded!
            _stage_and_promote(out_dir, work_out, [(work_json, log_json_path), (work_md, log_md_path)])
            _stage_and_promote(state_root, work_state, [])
            for day in target_days:
                news.mark_day_seen(day, reason="dev-v3", path=seen_days_path)
        return 0, entries
    finally:
        if work_root is not None and work_root.exists():
            shutil.rmtree(work_root, ignore_errors=True)


def compare_heldout_v3(
    cfg: config.AppConfig,
    day: str = "2026-12-30",
    r0_dir: Path = Path("creator_state/v3/round_0"),
    r5_dir: Path = Path("creator_state/v3/round_5"),
    out_dir: Path = Path("logs/heldout_v3"),
    pools_dir: Path = Path("data/pools"),
    articles_dir: Path = Path("data/articles"),
    client: llm.GroqClient | None = None,
) -> dict[str, Any]:
    """Compare round-0 vs learned v3 on the EXACT same candidate pool for 2026-12-30."""
    from crossword import loop

    fp = loop.verify_frozen_player(cfg)
    commit_hash = loop.current_code_commit()
    llm_client = client or llm.GroqClient(
        cache_dir=cfg.llm.cache_dir,
        base_url=cfg.llm.base_url,
        timeout_s=cfg.llm.timeout_s,
        max_retries=cfg.llm.max_retries,
    )
    arts = news.filter_usable(news.load_articles_file(articles_dir / f"{day}.json"), day, min_words=cfg.min_article_words)
    pool = loop._load_or_build_pool(day, arts, cfg, llm_client, pools_dir)

    out_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}
    for label, sdir in (("round_0", r0_dir), ("round_5", r5_dir)):
        am = AnchorModel.load(sdir)
        puzzle, _, meta = _run_one_v3_puzzle(
            puzzle_id=f"heldout-v3-{label}",
            day=day,
            arts=arts,
            pool=pool,
            am=am,
            cfg=cfg,
            llm_client=llm_client,
            seed=cfg.seed + 777,
            recent_answers=set(),
            fp=fp,
            commit_hash=commit_hash,
        )
        (out_dir / f"{label}.json").write_text(json.dumps(puzzle, indent=2, ensure_ascii=False), encoding="utf-8")
        results[label] = meta

    lines = [
        f"# Held-out Comparison v3 ({day}, same candidate pool, learning OFF)",
        "",
        "| State | spo | ent | ca | Sum \\|dist-5.5\\| | In [5,6] | Actual mix (L/H) | Calls | Tokens |",
        "|---|---:|---:|---:|---:|---:|---|---:|---:|",
    ]
    for label in ("round_0", "round_5"):
        m = results[label]
        s = m["solves"]
        am_x = m["actual_mix"]
        lines.append(
            f"| `{label}` | {s['sports_fan']} | {s['entertainment_fan']} | {s['current_affairs_fan']} | "
            f"{m['total_dist_to_target']:.1f} | {m['personas_in_band']}/3 | {am_x.get('low',0)}/{am_x.get('high',0)} | "
            f"{m['live_calls']} | {m['total_tokens']} |"
        )
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return results


def build_v3_offline_state(
    log_dirs: Sequence[Path] = (Path("logs/baseline"), Path("logs/dev"), Path("logs/dev_v3")),
    out_dir: Path = Path("creator_state/v3_offline"),
) -> dict[str, Any]:
    """Build a 4-cell AnchorModel offline from deduplicated logged plays with Beta(2,2) priors."""
    am = default_anchor_model(version=0)
    seen_keys: set[tuple[str, str, str, str]] = set()
    raw_attempts = 0
    deduped_attempts = 0
    duplicates_removed = 0
    files_read: list[str] = []
    solved_by_cell: dict[str, int] = {k: 0 for k in ANCHOR_CELLS}

    for ldir in log_dirs:
        if not ldir.exists():
            continue
        for p_path in sorted(ldir.glob("round_*.json")):
            puzzle = json.loads(p_path.read_text(encoding="utf-8"))
            files_read.append(str(p_path))
            news_date = str(puzzle["news_date"])
            words_by_id = {w["id"]: w for w in puzzle["words"]}
            for play in puzzle.get("plays", []):
                persona = str(play["persona"])
                if persona not in LIMIT:
                    continue
                for att in play.get("attempts", []):
                    raw_attempts += 1
                    w = words_by_id[att["word"]]
                    ans = str(w["answer"]).upper()
                    clue = str(w["clue"]).strip()
                    key = (news_date, persona, ans, clue)
                    if key in seen_keys:
                        duplicates_removed += 1
                        continue
                    seen_keys.add(key)
                    deduped_attempts += 1
                    ac, _ = anchor_info(clue, str(w["source"]["title"]), ans)
                    lvl = "high" if ac >= 2 else "low"
                    ckey = AnchorModel.cell_key(persona, str(w["topic"]), lvl)
                    solved = att["guess"] == ans
                    am.cells[ckey].update(solved)
                    am.obs_counts[ckey] = am.obs_counts.get(ckey, 0) + 1
                    if solved:
                        solved_by_cell[ckey] += 1

    am.version = 1
    am.min_low = 1
    am.save(out_dir)
    cell_summary = {
        k: {
            "n": am.obs_counts[k],
            "solved": solved_by_cell[k],
            "empirical_rate": round(solved_by_cell[k] / am.obs_counts[k], 4) if am.obs_counts[k] else None,
            "alpha": am.cells[k].alpha,
            "beta": am.cells[k].beta,
            "posterior_mean": round(am.cells[k].mean, 4),
        }
        for k in ANCHOR_CELLS
    }
    summary = {
        "model_type": "v3_offline",
        "prior": "Beta(2,2)",
        "min_low": 1,
        "sources": files_read,
        "raw_attempts": raw_attempts,
        "deduped_attempts": deduped_attempts,
        "duplicates_removed": duplicates_removed,
        "cells": cell_summary,
    }
    (out_dir / "build_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary
