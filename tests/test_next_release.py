"""Next release: native-script names, the two-country check, records that don't agree, gaps ranked by
money at stake and the Copyright Office proof card. All data here is made up."""

from datetime import date

import pytest

from rights_coach.checker import SongReport, check_song
from rights_coach.crosscheck import cross_check, iswc_problem, parse_entries
from rights_coach.health import (CHECK, GAP, NA, MONEY_NOTE, Action, HealthReport, Profile, SongAnswers, SongHealth,
                                 build_health, from_checklist, money_at_stake, royalty_reach, stream_split,
                                 to_checklist)
from rights_coach.names import DIFFERENT, SAME, UNKNOWN, VARIANT, compare_names
from rights_coach.places import home_society, places_shown
from rights_coach.records import RecordStore
from rights_coach.report import render_proof_cards, render_report

TODAY = date(2026, 12, 15)


# ---------- Native-script name matching (R19) ----------

@pytest.mark.parametrize("a, b, expected", [
    ("अरिजीत सिंह", "Arijit Singh", VARIANT),          # Devanagari
    ("ਦਿਲਜੀਤ ਦੋਸਾਂਝ", "Diljit Dosanjh", VARIANT),       # Gurmukhi
    ("அனிருத் ரவிச்சந்தர்", "Anirudh Ravichander", VARIANT),  # Tamil
    ("김민수", "Kim Min-su", VARIANT),                  # Hangul, family name first
    ("김민수", "Minsoo Kim", VARIANT),                  # family name last, another spelling
    ("이수만", "Lee Soo-man", VARIANT),                 # 이 is usually written Lee
    ("やまだ たろう", "Taro Yamada", VARIANT),           # kana, long vowel
    ("ヤマダ タロウ", "Yamada Tarō", VARIANT),
    ("山田太郎", "Taro Yamada", UNKNOWN),               # kanji can't be read by rule
    ("Kurt Cobain", "Cobain, Kurt", SAME),
    ("Ana Okafor-Lind", "Ana Okafor Lind", SAME),
    ("Sam Rivera", "Sam Riviera", VARIANT),            # a likely typo
    ("Jane Doe", "John Doe", DIFFERENT),
    ("Taro Yamada", "Hanako Yamada", DIFFERENT),
    ("Kurt Cobain", "", DIFFERENT),
])
def test_names_across_scripts(a, b, expected):
    assert compare_names(a, b) == expected


def test_native_script_writer_confirms_a_latin_record(tmp_path):
    path = tmp_path / "records.csv"
    path.write_text("registration_number,title,claimant,registration_date,type_of_work\n"
                    "PA9000000001,Hangang Paper Boats.,Kim Min-su,2024-03-01,Music\n"
                    "PA9000000002,Hangang Paper Boats.,Someone Else,2019-03-01,Music\n", encoding="utf-8")
    store = RecordStore.from_csv(path)
    rep = check_song(store, "Hangang Paper Boats", "김민수", 2024, today=TODAY)
    assert rep.status == "registered" and rep.match_basis == "writer_confirmed"
    # A different Hangul name doesn't confirm it.
    rep = check_song(store, "Hangang Paper Boats", "박지민", 2024, today=TODAY)
    assert rep.match_basis != "writer_confirmed"


# ---------- Two-country check (R16) ----------

def _rep(title, country="US", status="not_found"):
    return SongReport(title=title, writers="A Writer", year=2024, status=status, reason="r", country=country,
                      us_work=country in ("", "US"))


@pytest.mark.parametrize("country, society", [("India", "IPRS"), ("south korea", "KOMCA"), ("Korea", "KOMCA"),
                                              ("Japan", "JASRAC"), ("JP", "JASRAC"), ("US", None), ("", None),
                                              ("Brazil", None)])
def test_home_society_by_country(country, society):
    found = home_society(country)
    assert (found.name if found else None) == society


def test_home_society_check_adds_a_status_and_steps():
    reports = [_rep("Monsoon Song", "India"), _rep("Seoul Song", "South Korea"), _rep("Home Song")]
    answers = [SongAnswers(home="no"), SongAnswers(), SongAnswers()]
    h = build_health(reports, answers, Profile(pro_member="no"))
    assert [s.statuses["home"] for s in h.songs] == [GAP, CHECK, NA]
    ids = [a.id for a in h.actions]
    assert "home-iprs-register" in ids and "home-komca-check" in ids
    iprs = next(a for a in h.actions if a.id == "home-iprs-register")
    assert iprs.songs == ["Monsoon Song"] and "one performing rights society" in " ".join(iprs.steps)
    assert ids.index("home-iprs-register") < ids.index("co-register")   # before the Copyright Office
    pro_join = next(a for a in h.actions if a.id == "pro-join")
    assert any("IPRS, KOMCA or JASRAC" in step for step in pro_join.steps)
    # The home society is a money pipe, and ticking its action moves Royalty Reach.
    assert royalty_reach(h, {"home-iprs-register"}).after_pct > royalty_reach(h).after_pct
    # The column shows only when a song has a home society.
    assert "home" in places_shown([s.statuses for s in h.songs])
    assert "home" not in places_shown([{"mlc": "ok", "home": "na"}])
    html = render_report(h, set())
    assert "Home-country society" in html and "IPRS" in html


def test_non_writers_and_public_domain_skip_the_home_society():
    h = build_health([_rep("A", "India")], [SongAnswers()], Profile(writes=False))
    assert h.songs[0].statuses["home"] == NA
    h = build_health([_rep("B", "India", status="public_domain")], [SongAnswers()], Profile())
    assert h.songs[0].statuses["home"] == NA


def test_checklist_keeps_new_answers_and_reads_old_files():
    songs = [{"title": "Monsoon Song", "writers": "A", "year": 2024, "country": "India"}]
    answers = [SongAnswers(home="yes", songview_writers="A 50\nB 50", mlc_iswc="T-034.524.680-1")]
    text = to_checklist(songs, Profile(), answers, set(), today=TODAY)
    _, _, back, _ = from_checklist(text)
    assert back[0].home == "yes" and back[0].songview_writers == "A 50\nB 50" and back[0].mlc_iswc == "T-034.524.680-1"
    old = text.replace('"home": "yes"', '"old": 1')   # a file saved before this release
    assert from_checklist(old)[2][0].home == "unsure"


# ---------- Records that don't agree (R33, guided) ----------

def test_parse_entries_reads_names_and_shares():
    got = parse_entries("Sam Rivera 50%\nJo Park: 25\nLee Ji-eun (25)\nNo Share Person")
    assert [(e.name, e.share) for e in got] == [("Sam Rivera", 50), ("Jo Park", 25), ("Lee Ji-eun", 25),
                                                ("No Share Person", None)]


def test_iswc_check_digit():
    assert iswc_problem("T-034.524.680-1") == ""
    assert iswc_problem("T0345246801") == ""
    assert "last digit" in iswc_problem("T-034.524.680-2")
    assert "doesn't look like" in iswc_problem("12345")
    assert iswc_problem("") == ""


def test_records_that_agree_have_no_findings():
    c = cross_check("Lakeside Lights", "Sam Rivera; Jo Park", songview="Sam Rivera 50\nJo Park 50",
                    mlc="Sam Rivera 50\nJo Park 50", songview_iswc="T-034.524.680-1", mlc_iswc="T0345246801")
    assert c.findings == [] and c.compared == ["songview", "mlc"]


def test_every_kind_of_difference_is_flagged_with_where_to_fix():
    c = cross_check("Lakeside Lights", "Sam Rivera; Jo Park; 김민수",
                    songview="Sam Riviera 50\nJo Park 60\nKim Min-su 10",
                    mlc="Sam Rivera 50\nJo Park 30\nAlex Stone 10",
                    songview_iswc="T-034.524.680-1", mlc_iswc="T-111.111.111-4",
                    copyright_names=["Sam Riviera", "Jo Park"])
    kinds = {(f.place, f.kind) for f in c.findings}
    assert ("songview", "spelled_differently") in kinds          # Riviera, and 김민수 / Kim Min-su
    assert ("songview", "shares_total") in kinds                 # 120%
    assert ("mlc", "shares_total") in kinds                      # 90%
    assert ("mlc", "missing") in kinds and ("mlc", "extra") in kinds
    assert ("songview", "share_differs") in kinds                # Jo Park 60 vs 30
    assert ("mlc", "code_differs") in kinds and ("mlc", "code_invalid") not in kinds
    assert ("copyright", "spelled_differently") in kinds         # Sam Riviera
    assert all(f.fix for f in c.findings)
    text = " ".join(f.message for f in c.findings).lower()
    assert "wrong" not in text and "incorrect" not in text       # flagged, never judged


def test_differences_become_plan_actions_that_dont_change_reach():
    reports = [_rep("Lakeside Lights")]
    answers = [SongAnswers("no", "no")]
    checks = [cross_check("Lakeside Lights", "Sam Rivera", songview="Sam Riviera 100")]
    plain = build_health(reports, answers, Profile(mlc_member="no", pro_member="no"))
    with_checks = build_health(reports, answers, Profile(mlc_member="no", pro_member="no"), checks)
    act = next(a for a in with_checks.actions if a.id == "records-songview")
    assert act.place == "pro" and act.songs == ["Lakeside Lights"] and "thewla.org" in " ".join(act.steps)
    assert royalty_reach(with_checks, {"records-songview"}).after_pct == royalty_reach(plain).after_pct
    ids = [a.id for a in with_checks.actions]
    assert ids.index("pro-register") < ids.index("records-songview") < ids.index("co-register")


# ---------- Gaps ranked by money at stake (R39) ----------

def _money_report():
    songs = [SongHealth("A", {"mlc": GAP, "pro": GAP, "soundexchange": GAP, "copyright": GAP}),
             SongHealth("B", {"mlc": GAP, "pro": "ok", "soundexchange": GAP, "copyright": "ok"})]
    actions = [Action("mlc-join", "mlc", "Join the MLC", [], "https://x", "x"),
               Action("mlc-register", "mlc", "Register", [], "https://x", "x", songs=["A", "B"]),
               Action("pro-register", "pro", "Register", [], "https://x", "x", songs=["A"]),
               Action("sx-register", "soundexchange", "Register", [], "https://x", "x"),
               Action("co-register", "copyright", "Register", [], "https://x", "x", songs=["A"])]
    return HealthReport(songs, actions)


def test_money_ranking_adds_up_to_the_streams_at_stake():
    h = _money_report()
    gaps = money_at_stake(h, set(), 100_000)
    # Songwriter pipes: A-mlc, A-pro, B-mlc open, B-pro set up -> 3 of 4 open, 75,000 streams at stake.
    assert stream_split(h, set(), 100_000) == (25_000, 75_000)
    assert sum(g.streams for g in gaps) == 75_000
    # Each of the three songwriter actions sets up 25,000 streams (mlc-join and mlc-register share two pipes).
    assert {g.action.id for g in gaps[:3]} == {"pro-register", "mlc-join", "mlc-register"}
    assert all(g.streams == 25_000 and g.dollars == (20, 94) for g in gaps[:3])
    unpriced = [g for g in gaps if g.dollars is None]
    assert {g.action.id for g in unpriced} == {"sx-register", "co-register"}


def test_money_ranking_drops_done_actions_and_needs_streams():
    h = _money_report()
    assert "pro-register" not in [g.action.id for g in money_at_stake(h, {"pro-register"}, 100_000)]
    assert all(g.dollars is None for g in money_at_stake(h, set(), 0))


def _app_helpers():
    import pathlib
    path = pathlib.Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
    src = path.read_text(encoding="utf-8")
    ns: dict = {"__file__": str(path), "__name__": "helpers_only"}
    exec(compile(src[: src.index("def show_howto")], str(path), "exec"), ns)
    return ns


def test_money_ranking_box_has_the_note_source_and_escapes_titles():
    from rights_coach.coach import BANNED
    from rights_coach.health import PAY_RATE_SOURCE
    h = _money_report()
    h.songs[0].title = "<b>A</b>"
    h.actions[2].songs = ["<b>A</b>"]
    html = _app_helpers()["money_rank_html"](money_at_stake(h, set(), 100_000))
    assert "Gaps ranked by money at stake" in html and MONEY_NOTE in html and PAY_RATE_SOURCE in html
    assert "<b>A</b>" not in html and "&lt;b&gt;A&lt;/b&gt;" in html
    assert "About $20 to $94" in html and not BANNED.search(html)
    assert _app_helpers()["money_rank_html"](money_at_stake(h, set(), 0)) == ""


# ---------- Copyright Office proof card (R36) ----------

def test_proof_cards_show_the_record_and_label_it(tmp_path):
    path = tmp_path / "records.csv"
    path.write_text("registration_number,title,claimant,registration_date,type_of_work\n"
                    "PA9000000003,Lakeside Lights.,Sam Rivera; Jo <Park>,2024-03-01,Music\n",
                    encoding="utf-8")
    store = RecordStore.from_csv(path)
    rep = check_song(store, "Lakeside Lights", "Sam Rivera", 2024, today=TODAY)
    html = render_proof_cards([rep, _rep("Unmatched")], today=TODAY)
    assert "PA9000000003" in html and "2024-03-01" in html and "Sam Rivera; Jo &lt;Park&gt;" in html
    assert "not proof of ownership and not legal advice" in html
    assert "publicrecords.copyright.gov" in html and "help-supplementary" in html
    assert "<Park>" not in html and "$" not in html and "Unmatched" not in html
    assert "No Copyright Office records" in render_proof_cards([_rep("Unmatched")], today=TODAY)
