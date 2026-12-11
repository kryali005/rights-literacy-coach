"""Search US Copyright Office registration records stored in DuckDB.

The table is built by scripts/load_usco.py from the Office's public bulk
dataset (a US government work). Columns:
registration_number, title, claimant, registration_date, type_of_work, title_core,
and (in databases built after Dec 2026) title_variant and authors.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from .normalize import core_title, norm, variant_key

COLUMNS = ["registration_number", "title", "claimant", "registration_date", "type_of_work"]


@dataclass(frozen=True)
class Record:
    registration_number: str
    title: str
    claimant: str
    registration_date: str
    type_of_work: str
    authors: str = ""   # author names, when the bulk data provides them

    @property
    def kind(self) -> str:
        """song, recording or renewal, from the registration number prefix."""
        n = self.registration_number.upper()
        t = self.type_of_work.lower()
        if any(word in t for word in NON_MUSIC_WORDS):
            return "other"
        if n.startswith("RE"):
            return "renewal"
        if n.startswith("SR") or "sound" in self.type_of_work.lower() and "music" not in self.type_of_work.lower():
            return "recording"
        return "song"

    @property
    def year(self) -> int | None:
        try:
            return int(str(self.registration_date)[:4])
        except ValueError:
            return None


# Type-of-work words that mark a performing-arts (PA) record as not music: plays, films, books.
NON_MUSIC_WORDS = ("dramatic", "visual", "motion", "text", "literary")
SNAPSHOT_TABLE = "snapshot_info"


class RecordStore:
    def __init__(self, db_path: Path, table: str = "music_registrations"):
        self.db_path = Path(db_path)
        self.table = table
        self.con = duckdb.connect(str(self.db_path), read_only=self.db_path.exists())

    @classmethod
    def from_csv(cls, csv_path: Path, table: str = "music_registrations") -> "RecordStore":
        """An in-memory store from a small CSV (tests, demos, the sample data)."""
        store = cls.__new__(cls)
        store.db_path = Path(":memory:")
        store.table = table
        store.con = duckdb.connect(":memory:")
        store.con.execute(
            f"CREATE TABLE {table} AS SELECT * FROM read_csv_auto(?, all_varchar=true)", [str(csv_path)]
        )
        rows = store.con.execute(f"SELECT registration_number, title FROM {table}").fetchall()
        store.con.execute(f"ALTER TABLE {table} ADD COLUMN title_core VARCHAR")
        store.con.execute(f"ALTER TABLE {table} ADD COLUMN title_variant VARCHAR")
        for number, title in rows:
            store.con.execute(
                f"UPDATE {table} SET title_core = ?, title_variant = ? WHERE registration_number = ?",
                [core_title(title), variant_key(core_title(title)), number],
            )
        return store

    def data_through(self) -> str:
        """Last registration date the loaded data covers (YYYY-MM-DD), or "" if unknown (e.g. the sample)."""
        try:
            row = self.con.execute(f"SELECT data_through FROM {SNAPSHOT_TABLE} LIMIT 1").fetchone()
            return str(row[0]) if row and row[0] else ""
        except duckdb.Error:
            return ""

    def _columns(self) -> set[str]:
        if not hasattr(self, "_cols"):
            rows = self.con.execute(f"DESCRIBE {self.table}").fetchall()
            self._cols = {r[0] for r in rows}
        return self._cols

    def candidates(self, title: str, limit: int = 300) -> list[Record]:
        """Records whose title shares the query's most distinctive word (or its spelling variant)."""
        words = sorted(norm(title).split(), key=len, reverse=True)
        if not words:
            return []
        cols = self._columns()
        select = COLUMNS + (["authors"] if "authors" in cols else [])
        where, params = ["title_core LIKE ?"], [f"%{words[0]}%"]
        vwords = sorted(variant_key(title).split(), key=len, reverse=True)
        if "title_variant" in cols and vwords:
            where.append("title_variant LIKE ?")
            params.append(f"%{vwords[0]}%")
        sql = f"SELECT {', '.join(select)} FROM {self.table} WHERE {' OR '.join(where)} LIMIT {int(limit)}"
        rows = self.con.execute(sql, params).fetchall()
        return [Record(*[(v or "") for v in row]) for row in rows]
