import csv
from datetime import date
from pathlib import Path

import pytest

from rights_coach.checker import public_domain_cutoff, check_song
from rights_coach.coach import check_guardrails, explain_offline
from rights_coach.knowledge import allowed_sources, load_notes
from rights_coach.normalize import core_title, surnames
from rights_coach.records import RecordStore

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 9)


@pytest.fixture(scope="module")
def store():
    return RecordStore.from_csv(ROOT / "tests" / "fixtures" / "sample_records.csv")


def gold():
    return list(csv.DictReader(open(ROOT / "evals" / "test_songs.csv", encoding="utf-8")))


@pytest.mark.parametrize("row", gold(), ids=lambda r: f"{r['test_id']}-{r['title']}")
def test_gold_status(store, row):
    rep = check_song(store, row["title"], row["writers"], int(row["year"]), today=TODAY)
    assert rep.status == row["expected_status"], rep.reason


def test_near_miss_never_matches_famous_song(store):
    rep = check_song(store, "Smells Like Team Spirit", "Rowan Ellery", 2025, today=TODAY)
    assert rep.song_matches == []


def test_play_with_same_title_is_not_a_song(store):
    rep = check_song(store, "Smells Like Teen Spirit", "Kurt Cobain", 1991, today=TODAY)
    assert "PAu002590732" not in [m.registration_number for m in rep.song_matches]


def test_public_domain_cutoff_moves_each_year():
    assert public_domain_cutoff(95, date(2026, 12, 9)) == 1930
    assert public_domain_cutoff(95, date(2027, 1, 1)) == 1931


def test_core_title_drops_credits():
    assert core_title("Purple rain /Prince.") == "purple rain"


def test_surnames():
    assert surnames("Kurt Cobain; Dave Grohl") == ["cobain", "grohl"]


def test_every_note_has_a_source():
    notes = load_notes()
    assert notes and all(n.source.startswith("https://") for n in notes.values())


def test_offline_coach_passes_guardrails(store):
    reports = [check_song(store, r["title"], r["writers"], int(r["year"]), today=TODAY) for r in gold()]
    result = explain_offline(reports)
    assert check_guardrails(result, allowed_sources()) == []


def test_guardrails_catch_bad_answers():
    bad = {"songs": [{"title": "x", "next_step": "You are owed $500", "source_url": "https://example.com"}]}
    assert len(check_guardrails(bad, allowed_sources())) == 2
