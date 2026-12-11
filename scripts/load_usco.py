"""Load the Copyright Office's bulk registration CSVs into DuckDB, music only.

Download the Musical Works and Sound Recordings tabular CSVs from
https://copyright.gov/economic-research/usco-datasets/ into data/raw/, then:

    py scripts\\load_usco.py --inspect data\\raw\\<file>.csv   # see the columns first
    py scripts\\load_usco.py data\\raw\\*.csv                   # build data\\records.duckdb

The result is a slim, music-only snapshot: song (PA), recording (SR) and
renewal (RE) records, minus plays, films and books, and only the columns the
checker uses. It also records the last registration date it covers, which the
app shows next to every result. Upload that one file for the hosted app.

Column names in the bulk files can change between releases, so the loader
looks for the first matching name in COLUMN_CANDIDATES. If it can't find one,
it stops and prints the file's columns; add the right name to the list.
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
from datetime import date
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rights_coach.config import load_settings  # noqa: E402
from rights_coach.normalize import core_title, variant_key  # noqa: E402
from rights_coach.records import SNAPSHOT_TABLE  # noqa: E402

COLUMN_CANDIDATES = {
    "registration_number": ["reg_num", "registration_number", "registration number", "reg_number"],
    "title": ["title", "title_concatenated", "full_title", "title_statement"],
    "registration_date": ["reg_date", "registration_date", "effective_date", "effective date of registration"],
}
# Optional single columns. type_of_work is missing from some files, where the file name says the type.
OPTIONAL_CANDIDATES = {
    "type_of_work": ["work_type", "type_of_work", "type of work", "registration_class"],
}
# Name fields that the Office spreads over numbered columns (claimant_1_name, claimant_2_name, ...).
# All that exist are joined with "; ". Older single-column layouts are also accepted.
MULTI_CANDIDATES = {
    "claimant": [f"claimant_{i}_name" for i in range(1, 11)] + ["claimant", "claimants", "claimant_name"],
    "authors": [f"author_{i}_name" for i in range(1, 11)] + ["authors", "author", "author_name"],
}
# Keep only music: the renewals file covers every type of work (books, comics, films...).
MUSIC_TYPE_PATTERN = "music|sound"
NOT_MUSIC_PATTERN = "dramatic work"


def multi(columns: list[str], wanted: str) -> str:
    """SQL joining every matching name column, or '' when there are none."""
    lower = {c.lower().strip(): c for c in columns}
    found = [lower[n] for n in MULTI_CANDIDATES[wanted] if n in lower]
    if not found:
        return "''"
    return "concat_ws('; ', " + ", ".join(f'NULLIF(trim("{c}"), \'\')' for c in found) + ")"


def label_from_filename(path: str) -> str:
    """'reg_musical_work_2026_01.csv' -> 'musical work'; 'renewal_2026_01.csv' -> 'renewal'."""
    stem = Path(path).stem.lower()
    stem = stem.removeprefix("reg_")
    parts = [p for p in stem.split("_") if not p.isdigit()]
    return " ".join(parts)


def pick(columns: list[str], wanted: str, optional: bool = False) -> str | None:
    lower = {c.lower().strip(): c for c in columns}
    for name in (OPTIONAL_CANDIDATES if optional else COLUMN_CANDIDATES)[wanted]:
        if name in lower:
            return lower[name]
    if optional:
        return None
    raise SystemExit(f"No column for '{wanted}'. Columns in this file: {columns}")


def require_cloud() -> None:
    """Refuse to run on a personal computer: the data is built only on GitHub's servers.

    GitHub Actions sets GITHUB_ACTIONS=true. Anyone who deliberately wants a local build
    (for example a developer on a work machine) can set ALLOW_LOCAL_DATA_BUILD=1.
    """
    if os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("ALLOW_LOCAL_DATA_BUILD") == "1":
        return
    raise SystemExit(
        "Stopped: the music data is built only on GitHub, so it is never stored on this computer.\n"
        "Run the 'build-data' workflow from your repo's Actions tab instead."
    )


def main() -> None:
    require_cloud()
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="+")
    p.add_argument("--inspect", action="store_true", help="print the columns and 3 rows, then stop")
    p.add_argument("--data-through", default="",
                   help="last date the release covers, e.g. 2025-06-27 (default: latest date in the files)")
    args = p.parse_args()
    files = [f for pattern in args.files for f in glob.glob(pattern)]
    if not files:
        raise SystemExit("No files matched.")

    con = duckdb.connect()
    if args.inspect:
        print(con.execute("SELECT * FROM read_csv_auto(?, all_varchar=true) LIMIT 3", [files[0]]).df().T)
        return

    s = load_settings()
    s.duckdb_path.parent.mkdir(parents=True, exist_ok=True)
    out = duckdb.connect(str(s.duckdb_path))
    out.execute(f"DROP TABLE IF EXISTS {s.table}")
    out.execute(f"CREATE TABLE {s.table} (registration_number VARCHAR, title VARCHAR, claimant VARCHAR, "
                "registration_date VARCHAR, type_of_work VARCHAR, title_core VARCHAR, title_variant VARCHAR, "
                "authors VARCHAR)")
    out.create_function("core_title", core_title, ["VARCHAR"], "VARCHAR")
    out.create_function("variant_key", variant_key, ["VARCHAR"], "VARCHAR")

    for f in files:
        before = out.execute(f"SELECT count(*) FROM {s.table}").fetchone()[0]
        cols = con.execute("SELECT * FROM read_csv_auto(?, all_varchar=true) LIMIT 0", [f]).df().columns.tolist()
        c = {k: pick(cols, k) for k in COLUMN_CANDIDATES}
        claimant_sql = multi(cols, "claimant")
        authors_sql = multi(cols, "authors")
        tow = pick(cols, "type_of_work", optional=True)
        tow_sql = f'"{tow}"' if tow else "'" + label_from_filename(f).replace("'", "") + "'"
        print(f"{Path(f).name}: number={c['registration_number']}, title={c['title']}, "
              f"date={c['registration_date']}, type={tow or '(from file name)'}")
        out.execute(
            f"""INSERT INTO {s.table}
            SELECT "{c['registration_number']}", "{c['title']}", {claimant_sql},
                   "{c['registration_date']}", {tow_sql}, core_title("{c['title']}"),
                   variant_key(core_title("{c['title']}")), {authors_sql}
            FROM read_csv_auto(?, all_varchar=true, ignore_errors=true, max_line_size=20000000)
            WHERE coalesce("{c['title']}", '') <> ''
              AND regexp_matches(lower(coalesce({tow_sql}, '')), '{MUSIC_TYPE_PATTERN}')
              AND NOT regexp_matches(lower(coalesce({tow_sql}, '')), '{NOT_MUSIC_PATTERN}')""",
            [f],
        )
        kept = out.execute(f"SELECT count(*) FROM {s.table}").fetchone()[0] - before
        print(f"Loaded {f}: {kept:,} music records kept")
    out.execute(f"CREATE INDEX IF NOT EXISTS idx_core ON {s.table}(title_core)")
    out.execute(f"CREATE INDEX IF NOT EXISTS idx_variant ON {s.table}(title_variant)")
    latest = out.execute(f"SELECT max(registration_date) FROM {s.table} "
                         "WHERE regexp_matches(registration_date, '^\\d{4}-\\d{2}-\\d{2}')").fetchone()[0]
    data_through = args.data_through or (latest or "")[:10]
    # Spot check: well-known songs should be present (shows in the public build log).
    for t in ["purple rain", "smells like teen spirit", "shake it off", "rolling in the deep", "happy"]:
        n = out.execute(f"SELECT count(*) FROM {s.table} WHERE title_core = ?", [t]).fetchone()[0]
        print(f"Spot check '{t}': {n} records")
    out.execute(f"DROP TABLE IF EXISTS {SNAPSHOT_TABLE}")
    out.execute(f"CREATE TABLE {SNAPSHOT_TABLE} (data_through VARCHAR, built_on VARCHAR, source VARCHAR)")
    out.execute(f"INSERT INTO {SNAPSHOT_TABLE} VALUES (?, ?, ?)",
                [data_through, date.today().isoformat(), "https://copyright.gov/economic-research/usco-datasets/"])
    out.execute("CHECKPOINT")
    out.close()
    out = duckdb.connect(str(s.duckdb_path), read_only=True)
    total = out.execute(f"SELECT count(*) FROM {s.table}").fetchone()[0]
    size_mb = s.duckdb_path.stat().st_size / 1e6
    print(f"{total:,} music registrations in {s.duckdb_path} ({size_mb:,.0f} MB), covering through {data_through}")
    print(out.execute(f"SELECT substr(registration_date,1,4) AS year, count(*) AS n FROM {s.table} "
                      "GROUP BY 1 ORDER BY 1 DESC LIMIT 10").df())


if __name__ == "__main__":
    main()
