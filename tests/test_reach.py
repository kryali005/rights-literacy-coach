"""Royalty Reach: a no-dollar proxy that rises as gaps are fixed."""
from rights_coach.health import (GAP, NA, OK, Action, HealthReport, SongHealth, royalty_reach)


def _report():
    songs = [SongHealth("A", {"mlc": OK, "pro": GAP, "soundexchange": GAP, "copyright": GAP}),
             SongHealth("B", {"mlc": GAP, "pro": NA, "soundexchange": GAP, "copyright": OK})]
    actions = [Action("mlc-register", "mlc", "Register", [], "https://x", "x", songs=["B"]),
               Action("pro-register", "pro", "Register", [], "https://x", "x", songs=["A"]),
               Action("sx-register", "soundexchange", "Register", [], "https://x", "x")]
    return HealthReport(songs, actions)


def test_copyright_and_na_are_not_money_pipes():
    r = royalty_reach(_report())
    assert (r.total, r.connected, r.fixed) == (5, 1, 0) and r.now_pct == 20


def test_ticking_actions_fills_the_meter():
    r = royalty_reach(_report(), {"sx-register"})        # one action covers every song's SoundExchange pipe
    assert r.fixed == 2 and r.after_pct == 60 and r.now_pct == 20
    r = royalty_reach(_report(), {"sx-register", "mlc-register", "pro-register"})
    assert r.after_pct == 100 and r.open == 0


def test_no_dollar_amounts_anywhere():
    from rights_coach.report import render_report
    html = render_report(_report(), {"sx-register"})
    assert "Royalty Reach" in html and "$" not in html


def test_stream_split_uses_songwriter_pipes_only():
    from rights_coach.health import stream_split
    # songwriter pipes: A-mlc ok, A-pro gap, B-mlc gap -> 1 of 3 connected
    assert stream_split(_report(), set(), 90_000) == (30_000, 60_000)
    assert stream_split(_report(), {"mlc-register"}, 90_000) == (60_000, 30_000)
    assert stream_split(_report(), set(), 0) is None


def test_action_gain_shows_points_per_action():
    from rights_coach.health import action_gain
    assert action_gain(_report(), set(), "sx-register") == 40     # fixes 2 of 5 pipes
    assert action_gain(_report(), set(), "pro-register") == 20


def test_report_shows_streams_without_dollars():
    from rights_coach.report import render_report
    html = render_report(_report(), set(), streams=90_000)
    assert "60,000 not set up to pay you" in html and "1 in 7" in html and "$" not in html


def test_every_tick_moves_the_meter():
    r = HealthReport([SongHealth("A", {"mlc": NA, "pro": GAP, "soundexchange": NA, "copyright": OK})],
                     [Action("pro-check", "pro", "x", [], "https://x", "x"),
                      Action("pro-lookup", "pro", "x", [], "https://x", "x", songs=["A"])])
    from rights_coach.health import action_gain
    assert royalty_reach(r, {"pro-check"}).after_pct == 50 and action_gain(r, set(), "pro-check") == 50
    assert royalty_reach(r, {"pro-check", "pro-lookup"}).after_pct == 100


def test_dollar_range_is_rough_and_from_the_sourced_rates():
    from rights_coach.health import dollar_range, dollar_range_text
    assert dollar_range(50_000) == (40, 190)            # $800 and $3,743 per million, two significant figures
    assert dollar_range_text(dollar_range(50_000)) == "$40 to $190"
    assert dollar_range_text(dollar_range(1_000_000)) == "$800 to $3,700"
    assert dollar_range_text(dollar_range(200)) == "under $1"
    assert dollar_range_text(dollar_range(670)) == "under $1 to $3"   # low 0.54, high 2.51 rounds to 3
    assert dollar_range(0) is None
    assert dollar_range(10_000) == (8, 37)                         # songwriter side, whole song
    assert dollar_range(10_000, (3_000, 5_000)) == (30, 50)        # recording side


def test_step4_dollars_always_come_with_the_note_and_source():
    import importlib.util
    import pathlib
    from rights_coach.coach import BANNED
    from rights_coach.health import MONEY_NOTE, PAY_RATE_SOURCE, RECORDING_RATE_SOURCE
    path = pathlib.Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
    src = path.read_text(encoding="utf-8")
    # Load only the gauge helpers, without running the app.
    ns: dict = {"__file__": str(path), "__name__": "gauge_only"}
    head = src[: src.index("def show_howto")]
    exec(compile(head, str(path), "exec"), ns)
    html = ns["gauge_html"](20, 40, (30_000, 60_000))
    assert "About $48 to $220 a year" in html and MONEY_NOTE in html and PAY_RATE_SOURCE in html
    assert "Songwriter royalties only" in html and "Recording side (separate)" in html
    assert "About $270 to $450 a year" in html and RECORDING_RATE_SOURCE in html   # 90,000 streams, $3k-$5k/M
    assert html.count(MONEY_NOTE) == 1
    assert "co-writers and publishers" in html and not BANNED.search(html)
    assert "$" not in ns["gauge_html"](20, 40, None)    # no stream count picked: no dollars
