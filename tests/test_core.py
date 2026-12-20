import csv
from datetime import date
from pathlib import Path

import pytest

from rights_coach.checker import public_domain_cutoff, check_song
from rights_coach.coach import check_guardrails, explain_offline
from rights_coach.knowledge import allowed_sources, load_notes
from rights_coach.normalize import core_title, norm, surnames, variant_key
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
    rep = check_song(store, row["title"], row["writers"], int(row["year"]), today=TODAY, country=row["country"])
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
    reports = [check_song(store, r["title"], r["writers"], int(r["year"]), today=TODAY, country=r["country"])
               for r in gold()]
    result = explain_offline(reports)
    assert check_guardrails(result, allowed_sources()) == []


def test_guardrails_catch_bad_answers():
    bad = {"songs": [{"title": "x", "next_step": "You are owed $500", "source_url": "https://example.com"}]}
    assert len(check_guardrails(bad, allowed_sources())) == 2


# --- Dec 2026 update: rule fixes, Indic scripts, spelling variants, country of release ---

SYNTHETIC = """registration_number,title,claimant,registration_date,type_of_work
PA9000000001,Home.,Unrelated Publisher LLC,2019-01-01,Music
PA9000000002,Tum hi ho /Mithoon.,Test Music Co,2013-04-01,Music
PA9000000003,Shake It Off.,Taylor Swift Music,2014-08-19,Music
"""


@pytest.fixture(scope="module")
def synthetic(tmp_path_factory):
    """Made-up records (PA9... numbers) that exercise single rules; not real registrations."""
    path = tmp_path_factory.mktemp("data") / "synthetic.csv"
    path.write_text(SYNTHETIC, encoding="utf-8")
    return RecordStore.from_csv(path)


def test_common_title_with_one_unrelated_record_is_not_registered(synthetic):
    rep = check_song(synthetic, "Home", "Jane Doe", 2024, today=TODAY)
    assert rep.status == "possible_match" and rep.match_basis == "title_only"


def test_writer_in_claimant_confirms(synthetic):
    rep = check_song(synthetic, "Shake It Off", "Taylor Swift", 2014, today=TODAY)
    assert rep.status == "registered" and rep.match_basis == "writer_confirmed"


def test_co_publisher_filings_count_as_registered(store):
    rep = check_song(store, "Rolling in the Deep", "Adele Adkins", 2010, today=TODAY)
    assert rep.status == "registered" and rep.match_basis == "co_publishers"


def test_spelling_variant_is_possible_match_not_registered(synthetic):
    rep = check_song(synthetic, "Tum Hee Ho", "Mithoon", 2013, today=TODAY)
    assert rep.status == "possible_match" and rep.match_basis == "spelling_variant"
    assert [m.registration_number for m in rep.variant_matches] == ["PA9000000002"]


def test_devanagari_title_finds_latin_record(synthetic):
    rep = check_song(synthetic, "तुम ही हो", "Mithoon", 2013, today=TODAY)
    assert rep.song_matches and rep.song_matches[0].registration_number == "PA9000000002"


def test_transliteration_and_variant_key():
    assert norm("तुम ही हो") == "tum hi ho"
    assert variant_key("Pyaar") == variant_key("Pyar")
    assert variant_key("Zindagi") == variant_key("Jindagi")
    assert variant_key("Smells Like Teen Spirit") != variant_key("Smells Like Team Spirit")
    assert variant_key("Purple Rains") != variant_key("Purple Rain")


def test_foreign_song_gets_home_country_advice(synthetic):
    rep = check_song(synthetic, "Monsoon Over Marine Drive", "Arjun Bhatia", 2025, today=TODAY, country="India")
    assert rep.status == "not_found" and rep.us_work is False
    coached = explain_offline([rep])
    assert "foreign-works" in coached["songs"][0]["source_url"]
    assert check_guardrails(coached, allowed_sources()) == []


def test_blank_country_counts_as_us(synthetic):
    assert check_song(synthetic, "Nothing Here", "A B", 2025, today=TODAY).us_work is True


def test_records_download_needs_https_and_a_real_database(tmp_path):
    from rights_coach.service import download_records
    dest = tmp_path / "records.duckdb"
    assert download_records("", dest) is False
    assert download_records("http://example.com/records.duckdb", dest) is False
    assert not dest.exists()


def test_unclear_results_point_to_live_records(synthetic):
    rep = check_song(synthetic, "Home", "Jane Doe", 2024, today=TODAY)
    assert rep.live_check_url == "https://publicrecords.copyright.gov/"
    assert check_song(synthetic, "Shake It Off", "Taylor Swift", 2014, today=TODAY).live_check_url == ""


def test_sample_data_has_no_coverage_date(store):
    assert store.data_through() == ""


def test_data_build_refuses_to_run_on_a_personal_computer(monkeypatch):
    from scripts.load_usco import require_cloud
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("ALLOW_LOCAL_DATA_BUILD", raising=False)
    with pytest.raises(SystemExit):
        require_cloud()
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    require_cloud()


def test_repo_holds_no_pilot_data_files():
    """Only the public/fictional test files may be committed; pilot artists' data never is."""
    import subprocess
    try:
        files = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git not available")
    data_ext = (".csv", ".tsv", ".json", ".xlsx", ".xls", ".parquet", ".duckdb")
    # devcontainer.json holds editor settings that Streamlit adds, never artist data.
    # critic_*.csv: an outside reviewer's public test inputs and simulated records (SIM numbers), no artist data.
    allowed = {"evals/test_songs.csv", "tests/fixtures/sample_records.csv", ".devcontainer/devcontainer.json",
               "evals/critic_cases.csv", "evals/critic_records.csv"}
    unexpected = [f for f in files if f.lower().endswith(data_ext) and f not in allowed]
    assert unexpected == [], f"Data files must not be committed: {unexpected}"


def test_common_words_cannot_crowd_out_the_exact_title(tmp_path):
    """With thousands of titles containing 'happy', the exact 'Happy' registration must still be found."""
    rows = ["registration_number,title,claimant,registration_date,type_of_work"]
    rows += [f"PA9{i:09d},Happy song number {i}.,Someone,2010-01-01,Music" for i in range(1500)]
    rows += ["PA9999999999,Happy.,Test Music Co,2013-05-01,Music"]
    path = tmp_path / "crowded.csv"
    path.write_text("\n".join(rows), encoding="utf-8")
    rep = check_song(RecordStore.from_csv(path), "Happy", "Someone Else", 2013, today=TODAY)
    assert [m.registration_number for m in rep.song_matches] == ["PA9999999999"]


def test_searches_from_many_visitors_at_once(store):
    """Several visitors searching at the same moment must all get correct answers."""
    from concurrent.futures import ThreadPoolExecutor

    def one(_):
        return check_song(store, "Happy", "Pharrell Williams", 2013, today=TODAY).status

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(one, range(40)))
    assert set(results) == {"possible_match"}
