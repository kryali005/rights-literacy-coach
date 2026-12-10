"""Loads config.yaml so every tunable setting lives in one reviewed file."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class MatchSettings:
    min_title_score: float = 90
    writer_weight: float = 0.35
    same_work_year_window: int = 2


@dataclass(frozen=True)
class Settings:
    coach_model: str
    judge_model: str
    max_tokens: int
    match: MatchSettings
    public_domain_term_years: int
    duckdb_path: Path
    table: str
    prompt_version: str


def load_settings(path: Path | None = None, overrides: dict[str, Any] | None = None) -> Settings:
    raw = yaml.safe_load((path or ROOT / "config.yaml").read_text(encoding="utf-8"))
    match_raw = dict(raw.get("match", {}))
    if overrides:
        match_raw.update(overrides)
    known = set(MatchSettings.__dataclass_fields__)
    match_raw = {k: v for k, v in match_raw.items() if k in known}  # ignore retired settings
    return Settings(
        coach_model=raw["model"]["coach"],
        judge_model=raw["model"]["judge"],
        max_tokens=int(raw["model"].get("max_tokens", 1500)),
        match=MatchSettings(**match_raw),
        public_domain_term_years=int(raw["public_domain"]["term_years"]),
        duckdb_path=ROOT / raw["records"]["duckdb_path"],
        table=raw["records"]["table"],
        prompt_version=raw.get("prompt_version", "coach_v1"),
    )
