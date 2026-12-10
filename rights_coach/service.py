"""One entry point used by the web app, the MCP server and the evals."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

from .checker import SongReport, check_song
from .config import ROOT, Settings, load_settings
from .records import RecordStore

SAMPLE = ROOT / "tests" / "fixtures" / "sample_records.csv"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


@lru_cache(maxsize=1)
def get_store() -> RecordStore:
    """The full DuckDB data if it has been loaded, otherwise the small verified sample."""
    s = get_settings()
    if Path(s.duckdb_path).exists():
        return RecordStore(s.duckdb_path, s.table)
    return RecordStore.from_csv(SAMPLE, s.table)


def using_sample_data() -> bool:
    return not Path(get_settings().duckdb_path).exists()


def check(title: str, writers: str = "", year: int | None = None, today: date | None = None,
          country: str = "") -> SongReport:
    s = get_settings()
    return check_song(get_store(), title, writers, year, s.match, s.public_domain_term_years, today, country)


def check_many(songs: list[dict]) -> list[SongReport]:
    out = []
    for song in songs[:200]:  # hard cap per request
        year = song.get("year")
        out.append(check(str(song.get("title", "")).strip(), str(song.get("writers", "")),
                         int(year) if str(year or "").strip().isdigit() else None,
                         country=str(song.get("country") or "")))
    return out
