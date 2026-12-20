"""Fixes for an outside reviewer's test cases (Dec 2026): wrong writers, blank writers, impossible years,
typos and version tags. Uses simulated records (evals/critic_records.csv) and the public sample."""

from datetime import date
from pathlib import Path

import pytest

from rights_coach.checker import check_song
from rights_coach.coach import TEMPLATES, explain_offline, explanations_for
from rights_coach.normalize import strip_version
from rights_coach.records import RecordStore

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 19)


@pytest.fixture(scope="module")
def critic():
    return RecordStore.from_csv(ROOT / "evals" / "critic_records.csv")


@pytest.fixture(scope="module")
def sample():
    return RecordStore.from_csv(ROOT / "tests" / "fixtures" / "sample_records.csv")


def test_same_surname_different_first_name_is_not_registered(critic):
    rep = check_song(critic, "Don't Stop Believin'", "Nancy Perry", today=TODAY)
    assert rep.status == "possible_match" and rep.match_basis == "writer_mismatch"
    assert "Steve Perry" in rep.reason


def test_real_writer_still_registered(critic):
    rep = check_song(critic, "Don't Stop Believin'", "Steve Perry", today=TODAY)
    assert rep.status == "registered" and rep.match_basis == "writer_confirmed"


def test_a_word_in_the_title_is_not_a_writer(critic):
    rep = check_song(critic, "Eye of the Tiger", "Tony Tiger", today=TODAY)
    assert rep.status == "possible_match" and rep.match_basis == "writer_mismatch"


def test_record_naming_other_writers_says_so(critic):
    rep = check_song(critic, "Like a Prayer", "Cyndi Lauper", 1989, today=TODAY)
    assert rep.match_basis == "writer_mismatch" and "Madonna" in rep.reason


def test_blank_writer_warns_and_never_registers(critic):
    rep = check_song(critic, "Every Breath You Take", "", today=TODAY)
    assert rep.status == "possible_match" and rep.match_basis == "no_writer" and rep.warnings


def test_impossible_year_is_ignored_with_a_warning(critic):
    rep = check_song(critic, "Wonderwall", "Noel Gallagher", 2031, today=TODAY)
    assert rep.status == "registered" and any("2031" in w for w in rep.warnings)


def test_pre_1930_year_that_records_contradict_is_not_public_domain(critic):
    rep = check_song(critic, "Wonderwall", "Noel Gallagher", 1930, today=TODAY)
    assert rep.status != "public_domain" and any("check the year" in w for w in rep.warnings)


def test_real_public_domain_songs_stay_public_domain(sample):
    for title, writers, year in [("Take Me Out to the Ball Game", "Jack Norworth; Albert Von Tilzer", 1908),
                                 ("Swanee", "George Gershwin; Irving Caesar", 1919)]:
        rep = check_song(sample, title, writers, year, today=TODAY)
        assert rep.status == "public_domain" and not rep.warnings
        assert "You entered" in rep.reason


def test_version_tags_are_stripped():
    assert strip_version("Creep (Acoustic)") == "Creep"
    assert strip_version("Hello - Live at Wembley") == "Hello"
    assert strip_version("Song [Radio Edit]") == "Song"
    assert strip_version("Sweet Dreams (Are Made of This)") == "Sweet Dreams (Are Made of This)"
    assert strip_version("Live and Let Die") == "Live and Let Die"


def test_version_finds_the_original_song(critic):
    rep = check_song(critic, "Creep (Acoustic)", "Thom Yorke", today=TODAY)
    assert rep.status == "registered" and rep.searched_as == "Creep" and "Creep" in rep.reason


def test_registered_version_title_is_used_as_typed(sample):
    rep = check_song(sample, "Old Town Road (Remix)", "Montero Hill", 2021, today=TODAY)
    assert rep.searched_as == "" and rep.song_matches[0].registration_number == "PA0002334669"


def test_one_letter_typo_finds_the_close_title(critic):
    rep = check_song(critic, "Sweet Dreems (Are Made of This)", "Annie Lennox", today=TODAY)
    assert rep.status == "possible_match" and rep.match_basis == "near_title"
    assert rep.variant_matches[0].registration_number == "SIM0000010"


def test_near_miss_by_someone_else_stays_not_found_but_points_to_the_close_title(sample):
    rep = check_song(sample, "Smells Like Team Spirit", "Rowan Ellery", 2025, today=TODAY)
    assert rep.status == "not_found" and rep.closest_title == "smells like teen spirit"
    assert "check the spelling" in rep.reason


def test_not_found_advice_checks_spelling_before_registering(sample):
    rep = check_song(sample, "Rain Over Ballard Locks", "Mira Delacroix", 2025, today=TODAY)
    text = explain_offline([rep])["songs"][0]
    assert "spelling" in text["what_we_found"] and "Consider registering" not in text["next_step"]
    assert all("Consider registering" not in " ".join(t) for t in TEMPLATES.values())


def test_same_title_twice_keeps_each_explanation(critic):
    """The reviewer saw "Registered" over another entry's "possible match" text for the same title."""
    reports = [check_song(critic, "Every Breath You Take", "Sting", today=TODAY),
               check_song(critic, "Every Breath You Take", "", today=TODAY)]
    shown = explanations_for(reports, explain_offline(reports))
    assert "registration was found" in shown[0]["what_we_found"]
    assert "no writer was entered" in shown[1]["what_we_found"]
    # A coached list that doesn't line up falls back to the standard text for that song.
    assert explanations_for(reports, {"songs": [{"title": "Other"}]})[0]["what_we_found"] == shown[0]["what_we_found"]
