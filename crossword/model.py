from __future__ import annotations

import json
import random
import zlib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from starter.check_puzzle import LIMIT

PERSONA_TOPIC: dict[str, str] = {
    "sports_fan": "sports",
    "entertainment_fan": "entertainment",
    "current_affairs_fan": "current_affairs",
}

DEFAULT_BAND = (5, 6)
DEFAULT_TARGET = 5.5
DEFAULT_RESERVES = 4

# Design-guess priors (weak strength = 4 pseudo-observations; indirect mean = direct - 0.20).
DEFAULT_CELLS: dict[str, tuple[float, float]] = {
    "own|H|direct": (3.4, 0.6),     # mean 0.85
    "own|H|indirect": (2.6, 1.4),   # mean 0.65
    "own|B|direct": (2.8, 1.2),     # mean 0.70
    "own|B|indirect": (2.0, 2.0),   # mean 0.50
    "other|H|direct": (2.8, 1.2),   # mean 0.70
    "other|H|indirect": (2.0, 2.0), # mean 0.50
    "other|B|direct": (1.8, 2.2),   # mean 0.45
    "other|B|indirect": (1.0, 3.0), # mean 0.25
}


@dataclass
class BetaCell:
    alpha: float
    beta: float

    @property
    def mean(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    def update(self, solved: bool) -> None:
        if solved:
            self.alpha += 1.0
        else:
            self.beta += 1.0


@dataclass
class Policy:
    band: tuple[int, int] = DEFAULT_BAND
    target: float = DEFAULT_TARGET
    reserve_count: int = DEFAULT_RESERVES
    mc_runs: int = 500
    notes: str = "Round-0 design guesses (strength=4, indirect=direct-0.20)."
    help_level: int = 0

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "band": list(self.band),
            "target": self.target,
            "reserve_count": self.reserve_count,
            "mc_runs": self.mc_runs,
            "notes": self.notes,
        }
        if self.help_level != 0:
            out["help_level"] = self.help_level
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Policy":
        b = data.get("band", list(DEFAULT_BAND))
        return cls(
            band=(int(b[0]), int(b[1])),
            target=float(data.get("target", DEFAULT_TARGET)),
            reserve_count=int(data.get("reserve_count", DEFAULT_RESERVES)),
            mc_runs=int(data.get("mc_runs", 500)),
            notes=str(data.get("notes", "")),
            help_level=int(data.get("help_level", 0)),
        )


@dataclass
class DifficultyModel:
    cells: dict[str, BetaCell]
    policy: Policy = field(default_factory=Policy)
    version: int = 0
    obs_counts: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for k in self.cells:
            self.obs_counts.setdefault(k, 0)

    @staticmethod
    def cell_key(persona: str, topic: str, tier: str, style: str) -> str:
        exp = "own" if PERSONA_TOPIC.get(persona) == topic else "other"
        t = "H" if tier == "H" else "B"
        s = "indirect" if style == "indirect" else "direct"
        return f"{exp}|{t}|{s}"

    def prob(self, expertise: str, tier: str, style: str) -> float:
        key = f"{expertise}|{tier}|{style}"
        return self.cells[key].mean

    def prob_for_persona(self, persona: str, topic: str, tier: str, style: str) -> float:
        return self.cells[self.cell_key(persona, topic, tier, style)].mean

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "cells": {k: asdict(v) for k, v in sorted(self.cells.items())},
            "obs_counts": {k: int(self.obs_counts.get(k, 0)) for k in sorted(self.cells)},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], policy: Policy | None = None) -> "DifficultyModel":
        cells = {k: BetaCell(alpha=float(v["alpha"]), beta=float(v["beta"])) for k, v in data["cells"].items()}
        obs_raw = data.get("obs_counts", {})
        obs = {k: int(obs_raw.get(k, 0)) for k in cells}
        return cls(cells=cells, policy=policy or Policy(), version=int(data.get("version", 0)), obs_counts=obs)

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "difficulty_model.json").write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        (directory / "policy.json").write_text(
            json.dumps(self.policy.to_dict(), indent=2, sort_keys=True),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, directory: Path) -> "DifficultyModel":
        raw_model = json.loads((directory / "difficulty_model.json").read_text(encoding="utf-8"))
        policy_path = directory / "policy.json"
        policy = Policy.from_dict(json.loads(policy_path.read_text(encoding="utf-8"))) if policy_path.exists() else Policy()
        return cls.from_dict(raw_model, policy=policy)

    def copy(self) -> "DifficultyModel":
        return DifficultyModel(
            cells={k: BetaCell(v.alpha, v.beta) for k, v in self.cells.items()},
            policy=Policy(**asdict(self.policy)),
            version=self.version,
            obs_counts=dict(self.obs_counts),
        )


def default_model(version: int = 0) -> DifficultyModel:
    return DifficultyModel(
        cells={k: BetaCell(alpha=a, beta=b) for k, (a, b) in DEFAULT_CELLS.items()},
        policy=Policy(),
        version=version,
    )


def simulate_persona(
    probs: list[float],
    limit: int,
    seed: int = 42,
    n_runs: int = 500,
    band: tuple[int, int] = DEFAULT_BAND,
) -> dict[str, float]:
    """Monte Carlo simulation matching descending-probability attempts + give-up streak."""
    ordered = sorted(probs, reverse=True)
    rng = random.Random(seed)
    low, high = band
    in_band = 0
    total_solved = 0
    gave_up = 0
    for _ in range(n_runs):
        streak = 0
        solved = 0
        for p in ordered:
            if streak >= limit:
                break
            if rng.random() < p:
                solved += 1
                streak = 0
            else:
                streak += 1
        if streak >= limit:
            gave_up += 1
        if low <= solved <= high:
            in_band += 1
        total_solved += solved
    return {
        "p_in_band": in_band / n_runs,
        "mean_solves": total_solved / n_runs,
        "gave_up_rate": gave_up / n_runs,
    }


def predict_layout(
    words_info: list[tuple[str, str, str]],  # (topic, tier, style)
    dm: DifficultyModel,
    seed: int = 42,
    n_runs: int | None = None,
) -> dict[str, dict[str, float]]:
    runs = n_runs if n_runs is not None else dm.policy.mc_runs
    out: dict[str, dict[str, float]] = {}
    for persona, limit in sorted(LIMIT.items()):
        probs = [dm.prob_for_persona(persona, topic, tier, style) for topic, tier, style in words_info]
        out[persona] = simulate_persona(
            probs,
            limit=limit,
            seed=seed + zlib.crc32(persona.encode("utf-8")) % 997,
            n_runs=runs,
            band=dm.policy.band,
        )
    return out


def update_help_level(dm: DifficultyModel, solves: dict[str, int]) -> tuple[DifficultyModel, str]:
    """V2 adaptive rule: mean solves < 5 raises help_level (+1, max 2); > 6 lowers (-1, min 0)."""
    updated = dm.copy()
    mean_s = sum(solves.values()) / len(solves) if solves else 0.0
    before = dm.policy.help_level
    after = before
    if mean_s < 5.0:
        after = min(2, before + 1)
    elif mean_s > 6.0:
        after = max(0, before - 1)
    updated.policy.help_level = after

    desc = {
        0: "v1 default clues",
        1: "direct clues + named anchor",
        2: "direct clues + named anchor + plain description",
    }
    if after > before:
        reason = f"mean solves {mean_s:.2f}/8 (< 5.0), so help_level raised {before} -> {after} ({desc[after]})."
    elif after < before:
        reason = f"mean solves {mean_s:.2f}/8 (> 6.0), so help_level lowered {before} -> {after} ({desc[after]})."
    else:
        reason = f"mean solves {mean_s:.2f}/8 (kept help_level at {before}: {desc[before]})."
    return updated, reason


def update_from_round(
    dm: DifficultyModel,
    puzzle: dict[str, Any],
    word_meta: dict[str, tuple[str, str]],  # answer -> (tier, style)
    pred: dict[str, float] | None = None,
    prev_composition: dict[str, Any] | None = None,
    curr_composition: dict[str, Any] | None = None,
) -> tuple[DifficultyModel, dict[str, Any]]:
    """Update Beta cells from attempted word outcomes only (censoring unattempted words)."""
    updated = dm.copy()
    updated.version = dm.version + 1
    before_means = {k: cell.mean for k, cell in dm.cells.items()}
    before_obs = dict(dm.obs_counts)

    words_by_id = {w["id"]: w for w in puzzle["words"]}
    observations: list[dict[str, Any]] = []
    censored_count = 0
    obs_added: dict[str, int] = {k: 0 for k in dm.cells}
    solves_by_persona: dict[str, int] = {}

    for play in puzzle.get("plays", []):
        persona = play["persona"]
        if persona not in LIMIT:
            continue
        solves_by_persona[persona] = int(play["words_solved"])
        attempted_ids: set[str] = set()
        for order_idx, att in enumerate(play.get("attempts", [])):
            wid = att["word"]
            w = words_by_id[wid]
            ans = w["answer"]
            tier, style = word_meta[ans]
            solved = att["guess"] == ans
            ckey = DifficultyModel.cell_key(persona, w["topic"], tier, style)
            updated.cells[ckey].update(solved)
            updated.obs_counts[ckey] = updated.obs_counts.get(ckey, 0) + 1
            obs_added[ckey] = obs_added.get(ckey, 0) + 1
            attempted_ids.add(wid)
            observations.append(
                {
                    "persona": persona,
                    "word_id": wid,
                    "answer": ans,
                    "topic": w["topic"],
                    "tier": tier,
                    "style": style,
                    "cell": ckey,
                    "attempted": True,
                    "solved": solved,
                    "order_idx": order_idx,
                }
            )
        # Words never attempted (e.g. after give-up) are censored: logged, NOT counted as misses.
        for wid, w in words_by_id.items():
            if wid in attempted_ids:
                continue
            censored_count += 1
            ans = w["answer"]
            tier, style = word_meta[ans]
            ckey = DifficultyModel.cell_key(persona, w["topic"], tier, style)
            observations.append(
                {
                    "persona": persona,
                    "word_id": wid,
                    "answer": ans,
                    "topic": w["topic"],
                    "tier": tier,
                    "style": style,
                    "cell": ckey,
                    "attempted": False,
                    "solved": False,
                    "censored": True,
                }
            )

    cell_deltas: dict[str, dict[str, Any]] = {}
    for k in sorted(dm.cells):
        after_mean = updated.cells[k].mean
        cell_deltas[k] = {
            "before": round(before_means[k], 4),
            "after": round(after_mean, 4),
            "delta": round(after_mean - before_means[k], 4),
            "obs_added": obs_added.get(k, 0),
            "total_obs": updated.obs_counts.get(k, 0),
        }

    cal_err: dict[str, float] = {}
    if pred:
        for p, actual in solves_by_persona.items():
            if p in pred:
                cal_err[p] = round(actual - pred[p], 3)

    # Plain-words summary explaining what changed and why.
    low, high = dm.policy.band
    reasons = []
    for p in ("sports_fan", "entertainment_fan", "current_affairs_fan"):
        if p not in solves_by_persona:
            continue
        s = solves_by_persona[p]
        if s < low:
            reasons.append(f"{p} {s}/8 (too hard)")
        elif s > high:
            reasons.append(f"{p} {s}/8 (too easy)")
        else:
            reasons.append(f"{p} {s}/8 (in band)")

    moved = sorted(
        [(k, v) for k, v in cell_deltas.items() if v["obs_added"] > 0],
        key=lambda kv: -abs(kv[1]["delta"]),
    )
    if moved:
        top_k, top_v = moved[0]
        direction = "up" if top_v["delta"] >= 0 else "down"
        move_text = (
            f"Largest shift: {top_k} moved {direction} ({top_v['before']:.2f} -> {top_v['after']:.2f}, "
            f"n=+{top_v['obs_added']}/{top_v['total_obs']}); {len(moved)} cells updated, {censored_count} censored."
        )
    else:
        move_text = f"No attempted outcomes recorded ({censored_count} censored)."

    comp_shift = ""
    if prev_composition and curr_composition:
        pb = prev_composition.get("tiers", {}).get("B", 0)
        cb = curr_composition.get("tiers", {}).get("B", 0)
        pi = prev_composition.get("styles", {}).get("indirect", 0)
        ci = curr_composition.get("styles", {}).get("indirect", 0)
        comp_shift = f" Mix vs prior round: tier-B {pb}->{cb}, indirect {pi}->{ci}."

    plain_summary = f"After {', '.join(reasons)}: {move_text}{comp_shift}"
    report = {
        "cell_deltas": cell_deltas,
        "calibration_error": cal_err,
        "censored_count": censored_count,
        "observations": observations,
        "plain_summary": plain_summary,
        "obs_before": before_obs,
        "obs_after": dict(updated.obs_counts),
    }
    return updated, report


def _sim_sample_pool(rng: random.Random, pool_size: int = 24) -> list[tuple[str, str]]:
    """Realistic H/direct-heavy pool (~80% H, ~20% B across 3 main topics)."""
    topics = ("sports", "entertainment", "current_affairs")
    pool: list[tuple[str, str]] = []
    for i in range(pool_size):
        topic = topics[i % 3]
        tier = "B" if rng.random() < 0.20 else "H"
        pool.append((topic, tier))
    return pool


def _sim_choose_layout_and_styles(
    pool: list[tuple[str, str]],
    dm: DifficultyModel,
    rng: random.Random,
    seed: int,
) -> tuple[list[tuple[str, str]], list[str]]:
    # Sample 10 candidate 3/3/2-like layouts from the H-heavy pool and greedily pick styles.
    by_topic = {"sports": [], "entertainment": [], "current_affairs": []}
    for item in pool:
        by_topic[item[0]].append(item)
    best_score = float("-inf")
    best_words: list[tuple[str, str]] = []
    best_styles: list[str] = []
    for li in range(10):
        words = (
            rng.sample(by_topic["sports"], 3)
            + rng.sample(by_topic["entertainment"], 3)
            + rng.sample(by_topic["current_affairs"], 2)
        )
        styles = ["direct"] * 8
        info = [(t, tier, st) for (t, tier), st in zip(words, styles)]
        pred = predict_layout(info, dm, seed=seed + li * 13, n_runs=100)
        cur_score = sum(v["p_in_band"] for v in pred.values())
        for wi in range(8):
            alt = list(styles)
            alt[wi] = "indirect"
            info_alt = [(t, tier, st) for (t, tier), st in zip(words, alt)]
            pred_alt = predict_layout(info_alt, dm, seed=seed + li * 13, n_runs=100)
            alt_score = sum(v["p_in_band"] for v in pred_alt.values())
            if alt_score > cur_score:
                styles = alt
                cur_score = alt_score
        if cur_score > best_score:
            best_score = cur_score
            best_words = words
            best_styles = styles
    return best_words, best_styles


def _sim_play_true(
    words: list[tuple[str, str]],
    styles: list[str],
    true_probs: dict[str, float],
    rng: random.Random,
) -> tuple[dict[str, int], list[tuple[str, str, str, bool]]]:
    """Play one round against hidden true cell probabilities (with give-up censoring)."""
    solves: dict[str, int] = {}
    outcomes: list[tuple[str, str, str, bool]] = []  # (persona, cell_key, solved)
    for persona, limit in sorted(LIMIT.items()):
        # Order by true probability + small noise to mimic player confidence ranking.
        order = sorted(
            range(8),
            key=lambda i: -(true_probs[DifficultyModel.cell_key(persona, words[i][0], words[i][1], styles[i])] + rng.gauss(0, 0.08)),
        )
        streak = 0
        solved_n = 0
        for i in order:
            if streak >= limit:
                break
            ckey = DifficultyModel.cell_key(persona, words[i][0], words[i][1], styles[i])
            hit = rng.random() < true_probs[ckey]
            outcomes.append((persona, ckey, styles[i], hit))
            if hit:
                solved_n += 1
                streak = 0
            else:
                streak += 1
        solves[persona] = solved_n
    return solves, outcomes


def run_simulated_benchmark(n_seeds: int = 200, n_rounds: int = 5) -> dict[str, Any]:
    """Compare learning vs frozen across hidden true worlds under realistic H/direct-heavy data."""
    stats = {
        "learning": {"all_in_band_r5": 0, "persona_in_band_r5": 0, "persona_in_band_all": 0, "dist_r5": 0.0},
        "frozen": {"all_in_band_r5": 0, "persona_in_band_r5": 0, "persona_in_band_all": 0, "dist_r5": 0.0},
    }
    obs_sum = {k: 0 for k in DEFAULT_CELLS}
    low, high = DEFAULT_BAND

    for seed in range(n_seeds):
        rng_world = random.Random(10_000 + seed)
        # Hidden true probabilities shifted realistically away from round-0 priors (e.g. harder player).
        true_probs: dict[str, float] = {}
        for k, (a, b) in DEFAULT_CELLS.items():
            base = a / (a + b)
            shifted = base + rng_world.uniform(-0.25, 0.15)
            true_probs[k] = max(0.08, min(0.95, shifted))

        for mode in ("learning", "frozen"):
            dm = default_model(version=0)
            rng_mode = random.Random(50_000 + seed)
            for r in range(1, n_rounds + 1):
                pool = _sim_sample_pool(rng_mode, pool_size=24)
                words, styles = _sim_choose_layout_and_styles(pool, dm, rng_mode, seed=seed * 31 + r)
                solves, outcomes = _sim_play_true(words, styles, true_probs, rng_mode)
                in_b = sum(1 for v in solves.values() if low <= v <= high)
                stats[mode]["persona_in_band_all"] += in_b
                if r == n_rounds:
                    stats[mode]["persona_in_band_r5"] += in_b
                    if in_b == 3:
                        stats[mode]["all_in_band_r5"] += 1
                    stats[mode]["dist_r5"] += sum(abs(v - DEFAULT_TARGET) for v in solves.values())
                if mode == "learning":
                    for _, ckey, _, hit in outcomes:
                        dm.cells[ckey].update(hit)
                        dm.obs_counts[ckey] += 1
            if mode == "learning":
                for k in obs_sum:
                    obs_sum[k] += dm.obs_counts[k]

    def finalize(d: dict[str, Any]) -> dict[str, float]:
        return {
            "all_in_band_r5_rate": round(d["all_in_band_r5"] / n_seeds, 4),
            "persona_in_band_r5_rate": round(d["persona_in_band_r5"] / (n_seeds * 3), 4),
            "persona_in_band_all_rate": round(d["persona_in_band_all"] / (n_seeds * n_rounds * 3), 4),
            "mean_dist_r5": round(d["dist_r5"] / n_seeds, 3),
        }

    return {
        "n_seeds": n_seeds,
        "n_rounds": n_rounds,
        "learning": finalize(stats["learning"]),
        "frozen": finalize(stats["frozen"]),
        "mean_obs_per_cell": {k: round(obs_sum[k] / n_seeds, 2) for k in sorted(obs_sum)},
    }
