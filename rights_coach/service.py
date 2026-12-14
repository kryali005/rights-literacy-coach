"""One entry point used by the web app, the MCP server and the evals."""

from __future__ import annotations

import os
import threading
from datetime import date
from functools import lru_cache
from pathlib import Path

import duckdb
import requests

from .checker import SongReport, check_song
from .config import ROOT, Settings, load_settings
from .records import RecordStore

SAMPLE = ROOT / "tests" / "fixtures" / "sample_records.csv"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def download_records(url: str, dest: Path, timeout: int = 600) -> bool:
    """Download the music records database once (for hosted apps). True if a usable file is in place.

    The URL comes from the RECORDS_URL setting, e.g. a public Hugging Face dataset file:
    https://huggingface.co/datasets/<user>/<name>/resolve/main/records.duckdb
    """
    if dest.exists():
        return True
    if not url.startswith("https://"):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    try:
        with requests.get(url, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
        duckdb.connect(str(tmp), read_only=True).close()  # refuse anything that isn't a DuckDB file
        tmp.replace(dest)
        return True
    except Exception:  # network error, bad URL, or not a database: keep running on the sample
        tmp.unlink(missing_ok=True)
        return False


_download_lock = threading.Lock()


@lru_cache(maxsize=1)
def data_ready() -> bool:
    """True when the full database is available (downloading it first if RECORDS_URL is set).

    The lock means that when several visitors arrive while the app restarts, one downloads the
    file and the others wait for it, instead of each starting a copy.
    """
    s = get_settings()
    with _download_lock:
        return download_records(os.environ.get("RECORDS_URL", "").strip(), Path(s.duckdb_path))


@lru_cache(maxsize=1)
def get_store() -> RecordStore:
    """The full DuckDB data if it is available, otherwise the small verified sample."""
    s = get_settings()
    if data_ready():
        return RecordStore(s.duckdb_path, s.table)
    return RecordStore.from_csv(SAMPLE, s.table)


def using_sample_data() -> bool:
    return not data_ready()


def data_through() -> str:
    """Last registration date the searched data covers, or "" for the sample."""
    return get_store().data_through()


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
