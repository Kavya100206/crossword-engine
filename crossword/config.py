from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CONFIG_PATH = Path("config.toml")


@dataclass(frozen=True)
class DatesConfig:
    dev_days: tuple[str, ...]
    final_days: tuple[str, ...]
    spare_day: str


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    creator_model: str
    creator_cheap_model: str
    player_model: str
    cache_dir: Path
    timeout_s: int
    max_retries: int


@dataclass(frozen=True)
class AppConfig:
    dates: DatesConfig
    target_band: tuple[int, int]
    target_center: float
    seed: int
    min_article_words: int
    player_theta: float
    llm: LLMConfig


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))

    dates_raw = raw["dates"]
    dates = DatesConfig(
        dev_days=tuple(dates_raw["dev_days"]),
        final_days=tuple(dates_raw["final_days"]),
        spare_day=str(dates_raw["spare_day"]),
    )

    puzzle_raw = raw["puzzle"]
    band_list = puzzle_raw["target_band"]
    if len(band_list) != 2 or int(band_list[0]) > int(band_list[1]):
        raise ValueError("puzzle.target_band must be a [low, high] pair")

    llm_raw = raw["llm"]
    creator_model = str(llm_raw["creator_model"]).strip()
    creator_cheap_model = str(llm_raw["creator_cheap_model"]).strip()
    player_model = str(llm_raw["player_model"]).strip()
    if not creator_model or not player_model or not creator_cheap_model:
        raise ValueError("creator_model, creator_cheap_model, and player_model must be non-empty")
    if creator_model == player_model:
        raise ValueError("creator_model and player_model must be different")
    if creator_cheap_model == player_model:
        raise ValueError("creator_cheap_model and player_model must be different")

    llm_cfg = LLMConfig(
        base_url=str(llm_raw["base_url"]).rstrip("/"),
        creator_model=creator_model,
        creator_cheap_model=creator_cheap_model,
        player_model=player_model,
        cache_dir=Path(llm_raw["cache_dir"]),
        timeout_s=int(llm_raw["timeout_s"]),
        max_retries=int(llm_raw["max_retries"]),
    )

    return AppConfig(
        dates=dates,
        target_band=(int(band_list[0]), int(band_list[1])),
        target_center=float(puzzle_raw["target_center"]),
        seed=int(puzzle_raw["seed"]),
        min_article_words=int(puzzle_raw.get("min_article_words", 250)),
        player_theta=float(puzzle_raw.get("player_theta", 0.5)),
        llm=llm_cfg,
    )
