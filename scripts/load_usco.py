"""Load the Copyright Office's bulk registration CSVs into DuckDB, music only.

Download the Musical Works and Sound Recordings tabular CSVs from
https://copyright.gov/economic-research/usco-datasets/ into data/raw/, then:

    py scripts\\load_usco.py --inspect data\\raw\\<file>.csv   # see the columns first
    py scripts\\load_usco.py data\\raw\\*.csv                   # build data\\records.duckdb

Column names in the bulk files can change between releases, so the loader
looks for the first matching name in COLUMN_CANDIDATES. If it can't find one,
it stops and prints the file's columns; add the right name to the list.
"""

from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rights_coach.config import load_settings  # noqa: E402
from rights_coach.normalize import core_title, variant_key  # noqa: E402

COLUMN_CANDIDATES = {
    "registration_number": ["registration_number", "registration number", "reg_number", "copyright_number"],
    "title": ["title", "title_concatenated", "full_title", "title_statement"],
    "claimant": ["claimant", "claimants", "claimant_full_name", "claimant_name"],
    "registration_date": ["registration_date", "effective_date", "effective date of registration", "date"],
    "type_of_work": ["type_of_work", "type of work", "registration_class", "class"],
}
# Optional: used to confirm writers when present; left blank when no column matches.
OPTIONAL_CANDIDATES = {
    "authors": ["authors", "author", "author_name", "author_names", "names"],
}


def pick(columns: list[str], wanted: str, optional: bool = False) -> str | None:
    lower = {c.lower().strip(): c for c in columns}
    for name in (OPTIONAL_CANDIDATES if optional else COLUMN_CANDIDATES)[wanted]:
        if name in lower:
            return lower[name]
    if optional:
        return None
    raise SystemExit(f"No column for '{wanted}'. Columns in this file: {columns}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="+")
    p.add_argument("--inspect", action="store_true", help="print the columns and 3 rows, then stop")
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
        cols = con.execute("SELECT * FROM read_csv_auto(?, all_varchar=true) LIMIT 0", [f]).df().columns.tolist()
        c = {k: pick(cols, k) for k in COLUMN_CANDIDATES}
        authors = pick(cols, "authors", optional=True)
        authors_sql = f'"{authors}"' if authors else "''"
        out.execute(
            f"""INSERT INTO {s.table}
            SELECT "{c['registration_number']}", "{c['title']}", "{c['claimant']}",
                   "{c['registration_date']}", "{c['type_of_work']}", core_title("{c['title']}"),
                   variant_key(core_title("{c['title']}")), {authors_sql}
            FROM read_csv_auto(?, all_varchar=true)
            WHERE regexp_matches(upper("{c['registration_number']}"), '^(PA|SR|RE)')""",
            [f],
        )
        print(f"Loaded {f}")
    out.execute(f"CREATE INDEX IF NOT EXISTS idx_core ON {s.table}(title_core)")
    out.execute(f"CREATE INDEX IF NOT EXISTS idx_variant ON {s.table}(title_variant)")
    total = out.execute(f"SELECT count(*) FROM {s.table}").fetchone()[0]
    print(f"{total:,} music registrations in {s.duckdb_path}")
    print(out.execute(f"SELECT substr(registration_date,1,4) AS year, count(*) AS n FROM {s.table} "
                      "GROUP BY 1 ORDER BY 1 DESC LIMIT 10").df())


if __name__ == "__main__":
    main()
