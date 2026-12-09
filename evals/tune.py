"""Tune the matching settings against the gold test set (no model training).

    python evals/tune.py                 # print the best settings
    python evals/tune.py --data full     # tune on the full Copyright Office data

Grid-searches the settings in config.yaml and reports accuracy for each,
so every change to a threshold is backed by a measured result. Prefer the
simplest settings that tie for best. Grow the gold set before trusting a
change: 20 songs can be overfit.
"""

from __future__ import annotations

import argparse
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from run_evals import SAMPLE, run_lookup  # noqa: E402

from rights_coach.config import load_settings  # noqa: E402
from rights_coach.records import RecordStore  # noqa: E402

GRID = {
    "min_title_score": [85, 90, 95],
    "writer_weight": [0.2, 0.35, 0.5],
    "confident_score": [88, 92, 96],
    "same_work_year_window": [1, 2, 3],
}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", choices=["sample", "full"], default="sample")
    a = p.parse_args()
    settings = load_settings()
    store = RecordStore(settings.duckdb_path, settings.table) if a.data == "full" else RecordStore.from_csv(SAMPLE)

    results = []
    keys = list(GRID)
    for values in itertools.product(*GRID.values()):
        combo = dict(zip(keys, values))
        rows, _ = run_lookup(store, settings, combo)
        results.append((sum(ok for *_, ok in rows) / len(rows), combo))
    results.sort(key=lambda r: r[0], reverse=True)
    best = results[0][0]
    print(f"Best accuracy {best:.0%}; {sum(r[0] == best for r in results)} of {len(results)} settings tie.")
    print("Current config.yaml:", dict(settings.match.__dict__))
    for acc, combo in results[:5]:
        print(f"{acc:.0%}  {combo}")


if __name__ == "__main__":
    main()
