"""Upload data/records.duckdb to a public Hugging Face dataset, with a short data card.

Runs in the GitHub "build-data" workflow, so the data never needs to be on your laptop.
Needs two settings, given as environment variables:
    HF_TOKEN    a Hugging Face access token with write access to the dataset
    HF_DATASET  the dataset name, e.g. kryali005/rights-literacy-records

    python scripts/publish_snapshot.py            # upload
    python scripts/publish_snapshot.py --dry-run  # check the file and print what would happen
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rights_coach.config import load_settings  # noqa: E402
from rights_coach.records import SNAPSHOT_TABLE  # noqa: E402
from scripts.load_usco import require_cloud  # noqa: E402

CARD = """---
license: other
license_name: us-government-work
pretty_name: US Copyright Office music registrations (snapshot)
tags: [music, copyright, public-records]
---
# US Copyright Office music registrations: snapshot for the Rights Literacy Coach

A slim, music-only copy of the US Copyright Office's public registration bulk data
(musical works, sound recordings and renewals), built for the free
[Rights Literacy Coach](https://github.com/{repo}).

- **Covers registrations through:** {data_through}
- **Records:** {rows:,}
- **Built on:** {built_on}
- **Source:** {source}

This is a US government work. Per the Copyright Office, the bulk data "does not replace or
supersede the online public catalog" and "should not be relied on for legal matters."
For current records, search https://publicrecords.copyright.gov/.
"""


def main() -> None:
    require_cloud()
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    s = load_settings()
    path = Path(s.duckdb_path)
    if not path.exists():
        raise SystemExit(f"{path} not found. Run scripts/load_usco.py first.")
    con = duckdb.connect(str(path), read_only=True)
    rows = con.execute(f"SELECT count(*) FROM {s.table}").fetchone()[0]
    data_through, built_on, source = con.execute(
        f"SELECT data_through, built_on, source FROM {SNAPSHOT_TABLE}").fetchone()
    con.close()
    if rows == 0:
        raise SystemExit("The snapshot is empty; not uploading.")

    dataset = os.environ.get("HF_DATASET", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "kryali005/rights-literacy-coach")
    card = CARD.format(repo=repo, data_through=data_through, rows=rows, built_on=built_on, source=source)
    url = f"https://huggingface.co/datasets/{dataset}/resolve/main/records.duckdb"
    print(f"{rows:,} records through {data_through}, {path.stat().st_size / 1e6:,.0f} MB")

    if args.dry_run:
        print(f"Dry run: would upload to {dataset or '<HF_DATASET not set>'}\nRECORDS_URL would be: {url}")
        return

    token = os.environ.get("HF_TOKEN", "").strip()
    if not token or not dataset:
        raise SystemExit("Set HF_TOKEN and HF_DATASET first.")
    from huggingface_hub import HfApi

    api = HfApi(token=token)
    api.create_repo(dataset, repo_type="dataset", exist_ok=True, private=False)
    api.upload_file(path_or_fileobj=card.encode("utf-8"), path_in_repo="README.md",
                    repo_id=dataset, repo_type="dataset", commit_message="Update data card")
    api.upload_file(path_or_fileobj=str(path), path_in_repo="records.duckdb", repo_id=dataset,
                    repo_type="dataset", commit_message=f"Snapshot through {data_through}")
    print(f"Uploaded. Use this as RECORDS_URL in Streamlit secrets:\n{url}")


if __name__ == "__main__":
    main()
