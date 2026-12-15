"""Tests for the royalty health check, the action plan, the checklist file and the report."""

from datetime import date

import pytest

from rights_coach.checker import SongReport
from rights_coach.health import (
    CHECK, GAP, NA, OK, OPTIONAL, Profile, SongAnswers, build_health, from_checklist, to_checklist,
)
from rights_coach.places import LINKS, PLACES, days_until_deadline
from rights_coach.report import render_handout, render_report

TODAY = date(2026, 12, 14)


def rep(title, status="not_found", us_work=True):
    return SongReport(title=title, writers="A Writer", year=2024, status=status, reason="r", us_work=us_work)


def ids(health):
    return [a.id for a in health.actions]


def test_everything_set_up_means_no_actions():
    p = Profile(mlc_member="yes", pro_member="yes", sx_registered="yes", sx_unclaimed_found="no",
                mlc_lookup_found="no")
    h = build_health([rep("Song", "registered")], [SongAnswers("yes", "yes")], p)
    assert h.songs[0].statuses == {"mlc": OK, "pro": OK, "soundexchange": OK, "home": NA, "copyright": OK}
    assert h.actions == []


def test_mlc_actions_come_first_and_carry_the_deadline():
    p = Profile(mlc_member="no", pro_member="no", sx_registered="no")
    h = build_health([rep("Song")], [SongAnswers("no", "no")], p)
    order = [a.place for a in h.actions]
    assert order[0] == "mlc" and order.index("soundexchange") < order.index("pro") < order.index("copyright")
    assert all(a.deadline for a in h.actions if a.place == "mlc")
    assert {"mlc-join", "mlc-register", "sx-register", "pro-join", "pro-register", "co-register"} <= set(ids(h))


def test_unsure_answers_become_find_out_steps():
    h = build_health([rep("Song", "possible_match")], [SongAnswers()], Profile())
    assert h.songs[0].statuses == {"mlc": CHECK, "pro": CHECK, "soundexchange": CHECK, "home": NA,
                                     "copyright": CHECK}
    assert {"mlc-check-member", "mlc-lookup", "mlc-artist-lookup", "sx-unclaimed-search",
            "sx-check-registration", "pro-check-member", "pro-lookup", "co-confirm"} == set(ids(h))


def test_songs_are_grouped_into_one_action_per_place():
    p = Profile(mlc_member="yes")
    h = build_health([rep("A"), rep("B"), rep("C")], [SongAnswers("no"), SongAnswers("yes"), SongAnswers("no")], p)
    reg = next(a for a in h.actions if a.id == "mlc-register")
    assert reg.songs == ["A", "C"]


def test_roles_decide_which_places_apply():
    performer_only = Profile(writes=False, performs=True, owns_masters=False)
    h = build_health([rep("Song")], [SongAnswers()], performer_only)
    assert h.songs[0].statuses["mlc"] == NA and h.songs[0].statuses["pro"] == NA
    assert not any(a.place in ("mlc", "pro") for a in h.actions)
    writer_only = Profile(writes=True, performs=False, owns_masters=False)
    h = build_health([rep("Song")], [SongAnswers()], writer_only)
    assert h.songs[0].statuses["soundexchange"] == NA


def test_public_domain_and_foreign_songs():
    h = build_health([rep("Old", "public_domain"), rep("Abroad", "not_found", us_work=False)],
                     [SongAnswers(), SongAnswers()], Profile())
    assert h.songs[0].statuses["mlc"] == NA and h.songs[0].statuses["copyright"] == NA
    assert h.songs[1].statuses["copyright"] == OPTIONAL
    assert not any(a.id == "co-register" for a in h.actions)


def test_checklist_round_trip():
    songs = [{"title": "तुम ही हो", "writers": "X", "year": 2013, "country": "India"}]
    p = Profile(mlc_member="no", writes=True, performs=False)
    answers = [SongAnswers("no", "unsure")]
    text = to_checklist(songs, p, answers, {"mlc-join"}, today=TODAY)
    s2, p2, a2, d2 = from_checklist(text)
    assert s2 == songs and p2 == p and a2 == answers and d2 == {"mlc-join"}


@pytest.mark.parametrize("bad", ["not json", "[]", '{"format": "something else"}',
                                 '{"format": "rights-check-checklist", "version": 99}'])
def test_checklist_rejects_other_files(bad):
    with pytest.raises(ValueError):
        from_checklist(bad)


def test_checklist_ignores_bad_values():
    text = ('{"format": "rights-check-checklist", "version": 1, "songs": [{"title": "Ok", "year": "abc"}, '
            '{"title": ""}], "profile": {"mlc_member": "maybe", "writes": "yes"}, '
            '"answers": [{"mlc": "<script>"}], "done": ["mlc-join", 5]}')
    songs, p, answers, done = from_checklist(text)
    assert songs == [{"title": "Ok", "writers": "", "year": "", "country": ""}]
    assert p.mlc_member == "unsure" and p.writes is True and answers[0].mlc == "unsure" and done == {"mlc-join"}


def test_report_escapes_artist_text_and_has_no_scripts():
    h = build_health([rep("<script>alert(1)</script>")], [SongAnswers("no", "no")], Profile(mlc_member="no"))
    html = render_report(h, {"mlc-join"}, today=TODAY)
    assert "<script" not in html and "&lt;script&gt;" in html
    assert "☑" in html and "Deadline" in html
    assert "<script" not in render_handout(TODAY)


def test_links_are_official_https_pages():
    urls = list(LINKS.values()) + [p.search_url for p in PLACES.values()]
    allowed = ("themlc.com", "bmi.com", "ascap.com", "soundexchange.com", "copyright.gov", "iprs.org", "thewla.org")
    assert all(u.startswith("https://") and any(d in u for d in allowed) for u in urls)


def test_deadline_countdown():
    assert days_until_deadline(TODAY) == 108
