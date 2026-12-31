from __future__ import annotations

import json
import random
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

    def to_dict(self) -> dict[str, Any]:
        return {
            "band": list(self.band),
            "target": self.target,
            "reserve_count": self.reserve_count,
            "mc_runs": self.mc_runs,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Policy":
        b = data.get("band", list(DEFAULT_BAND))
        return cls(
            band=(int(b[0]), int(b[1])),
            target=float(data.get("target", DEFAULT_TARGET)),
            reserve_count=int(data.get("reserve_count", DEFAULT_RESERVES)),
            mc_runs=int(data.get("mc_runs", 500)),
            notes=str(data.get("notes", "")),
        )


@dataclass
class DifficultyModel:
    cells: dict[str, BetaCell]
    policy: Policy = field(default_factory=Policy)
    version: int = 0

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
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], policy: Policy | None = None) -> "DifficultyModel":
        cells = {k: BetaCell(alpha=float(v["alpha"]), beta=float(v["beta"])) for k, v in data["cells"].items()}
        return cls(cells=cells, policy=policy or Policy(), version=int(data.get("version", 0)))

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
            seed=seed + hash(persona) % 997,
            n_runs=runs,
            band=dm.policy.band,
        )
    return out
