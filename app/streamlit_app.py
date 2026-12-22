"""JiyaCues (formerly Rights Check): a five-step royalty health check for independent artists.

1 Your songs  2 Copyright check  3 Royalty checks  4 Your plan  5 Report and save

Run locally:  streamlit run app/streamlit_app.py
Hosted:       Streamlit Community Cloud. Optional secrets: RECORDS_URL, ANTHROPIC_API_KEY, FEEDBACK_URL, AI_EXPLANATIONS ("off" to pause AI).
Nothing an artist enters is stored: they keep a checklist file to resume later.
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:  # hosted secrets -> environment, before the service layer reads them
    for _key in ("RECORDS_URL", "ANTHROPIC_API_KEY", "FEEDBACK_URL", "AI_EXPLANATIONS"):
        if _key in st.secrets and not os.environ.get(_key):
            os.environ[_key] = str(st.secrets[_key])
except Exception:
    pass

from rights_coach.brand import (APP_NAME, DISCLAIMER, FOOTER, HOWTO_STEPS, HOWTO_TIPS, HOWTO_WHAT,  # noqa: E402
                                HOWTO_WHY, MADE_BY, PLACE_CARDS, REACH_NOTE, TAGLINE, BULK_LIST_PROMPT,
                                BULK_LIST_TIPS, AI_LABEL, CONSENT_LABEL, PRIVACY_URL, TERMS_UPDATED,
                                terms_sections)
from rights_coach.coach import explain, explanations_for  # noqa: E402
from rights_coach.health import (  # noqa: E402
    MAX_SONGS, MLC_WAITING_SHARE, MLC_WAITING_SOURCE, NO, STATUS_LABEL, STATUS_SYMBOL, UNSURE, YES, Profile, SongAnswers, build_health,
    MLC_HISTORICAL_SOURCE, MLC_HISTORICAL_UNPAID, MONEY_NOTE, PAY_PER_MILLION_STREAMS, PAY_RATE_LABEL,
    PAY_RATE_SOURCE, RECORDING_PAY_PER_MILLION_STREAMS, RECORDING_RATE_LABEL, RECORDING_RATE_SOURCE, STREAM_CHOICES, action_gain, dollar_range, dollar_range_text, from_checklist, royalty_reach, stream_split, to_checklist,
    money_at_stake,
)
from rights_coach.crosscheck import DISAGREE_NOTE, cross_check  # noqa: E402
from rights_coach.places import (LINKS, PLACES, copyright_search_url, deadline_notice,  # noqa: E402
                                 first_writer, home_society, mlc_search_url, places_shown, songview_search_url)
from rights_coach.report import proof_cards, render_handout, render_proof_cards, render_report  # noqa: E402
from rights_coach.service import check_many, data_through, get_settings, using_sample_data  # noqa: E402

STEPS = ["Your songs", "Copyright check", "Royalty checks", "Your plan", "Report and save"]
COPYRIGHT_LABELS = {
    "registered": "Registered", "possible_match": "Possible match, please confirm",
    "renewal_found": "Pre-1978: renewal found", "public_domain": "Public domain (US)",
    "not_found": "No match found, check the spelling",
}
BASIS_LABELS = {  # possible matches, by why they matched
    "writer_mismatch": "Title found, different writers", "no_writer": "Title found, no writer entered",
    "near_title": "Close title found, check the spelling",
}


def copyright_label(r) -> str:
    """The Step 2 label, from the same report as the text under it."""
    label = BASIS_LABELS.get(r.match_basis, COPYRIGHT_LABELS[r.status]) if r.status == "possible_match" \
        else COPYRIGHT_LABELS[r.status]
    return f"⚠️ {label}" if r.warnings else label
ANSWER_LABELS = {YES: "Yes", NO: "No", UNSURE: "Not sure"}
TEMPLATE = ("title,writers,year,country\n"
            "My First Song,Your Name; Co-writer Name,2024,US\n"
            "Mera Pehla Geet,Your Name,2025,India\n")
SAMPLE_SONGS = [  # made-up songs for workshops and demos
    {"title": "Lakeside Lights", "writers": "Sam Rivera; Jo Park", "year": 2023, "country": "US"},
    {"title": "Monsoon Over Marine Drive", "writers": "Arjun Bhatia", "year": 2025, "country": "India"},
    {"title": "Paper Boats", "writers": "Sam Rivera", "year": 2021, "country": "US"},
]

st.set_page_config(page_title=APP_NAME, page_icon="🎶")
HERO = (Path(__file__).resolve().parent / "assets" / "hero.svg").read_text(encoding="utf-8")
STEP_ICONS = ["🎤", "📜", "🔎", "🗺️", "💾"]


def place_cards_html() -> str:
    """The four places as colored cards. Static text from brand.py only, never anything a visitor typed."""
    cards = "".join(
        f"<div style='flex:1 1 150px;background:{bg};border-left:6px solid {fg};border-radius:12px;"
        f"padding:.7rem .8rem'><div style='font-weight:700;color:#002244'>{name}</div>"
        f"<div style='font-size:.88rem;color:#334455'>{text}</div></div>"
        for name, text, fg, bg in PLACE_CARDS)
    return f"<div style='display:flex;flex-wrap:wrap;gap:.6rem;margin:.4rem 0 1rem'>{cards}</div>"


def money_html(risk_streams: int, total_streams: int) -> str:
    """Rough yearly dollar ranges: songwriter royalties at stake on streams not set up to pay, and the separate
    recording side on all streams, each with its source, then the guidance note. Only numbers and text the app
    wrote go into this HTML."""
    rng = dollar_range(risk_streams)
    rec = dollar_range(total_streams, RECORDING_PAY_PER_MILLION_STREAMS)
    if not rng and not rec:
        return ""
    small = "font-size:12px;color:#5b6b7a;margin-top:4px"
    out = ("<div style='background:#FFF8E1;border:1px solid #E0B400;border-radius:8px;padding:10px 14px;"
           "margin:0 0 14px;color:#002244'>")
    if rng:
        low_rate, high_rate = PAY_PER_MILLION_STREAMS
        out += ("<div style='font-size:13px'><b>Songwriter royalties only:</b> what could be at stake on the "
                "streams not set up to pay you</div>"
                f"<div style='font-size:24px;font-weight:600'>About {dollar_range_text(rng)} a year</div>"
                f"<div style='{small}'>For the whole song, shared among all its co-writers and publishers, so "
                f"your share may be smaller. Based on US payouts of ${low_rate:,} to ${high_rate:,} per million "
                f"streams, depending on the service (<a href='{PAY_RATE_SOURCE}' target='_blank' "
                f"rel='noopener'>{PAY_RATE_LABEL}</a>).</div>")
    if rec:
        low_rate, high_rate = RECORDING_PAY_PER_MILLION_STREAMS
        out += ("<div style='font-size:13px;margin-top:10px'><b>Recording side (separate):</b> what your "
                f"{total_streams:,} streams may earn the owner of the recording</div>"
                f"<div style='font-size:20px;font-weight:600'>About {dollar_range_text(rec)} a year</div>"
                f"<div style='{small}'>Paid through your distributor or label, before their cut. Registering "
                "with the MLC, a PRO or the Copyright Office doesn't change it. Based on "
                f"${low_rate:,} to ${high_rate:,} per million streams (<a href='{RECORDING_RATE_SOURCE}' "
                f"target='_blank' rel='noopener'>{RECORDING_RATE_LABEL}</a>).</div>")
    return out + f"<div style='font-size:13px;font-weight:600;margin-top:8px'>{MONEY_NOTE}</div></div>"


def money_rank_html(gaps) -> str:
    """Gaps ranked by money at stake (Step 4 only), with the guidance note and the rate source.
    Action titles and song titles are escaped: song titles are typed by the visitor."""
    from html import escape
    priced = [g for g in gaps if g.dollars]
    if not priced:
        return ""
    rows = "".join(
        f"<tr><td style='padding:4px 8px'>{i}</td><td style='padding:4px 8px'>{escape(g.action.title)}"
        + (f"<div style='font-size:12px;color:#5b6b7a'>{escape(', '.join(g.action.songs))}</div>" if g.action.songs else "")
        + f"</td><td style='padding:4px 8px;text-align:right'>{g.streams:,}</td>"
        f"<td style='padding:4px 8px;text-align:right'>About {dollar_range_text(g.dollars)}</td></tr>"
        for i, g in enumerate(priced, 1))
    return ("<div style='margin:0 0 14px;color:#002244'><div style='font-weight:600;margin-bottom:4px'>"
            "Gaps ranked by money at stake</div><table style='border-collapse:collapse;width:100%;font-size:14px'>"
            "<tr style='background:#EEF1F2'><th style='padding:4px 8px;text-align:left'>#</th>"
            "<th style='padding:4px 8px;text-align:left'>What to do</th>"
            "<th style='padding:4px 8px;text-align:right'>Streams it sets up</th>"
            "<th style='padding:4px 8px;text-align:right'>Rough songwriter royalties a year</th></tr>"
            f"{rows}</table><div style='font-size:12px;color:#5b6b7a;margin-top:4px'>Songwriter side only, for the "
            "whole song and shared among its co-writers and publishers. Streams are split evenly across your "
            f"songs. Rates: <a href='{PAY_RATE_SOURCE}' target='_blank' rel='noopener'>{PAY_RATE_LABEL}</a>. "
            "Actions at SoundExchange, home societies and the Copyright Office aren't paid per US stream, so "
            f"they aren't priced.</div><div style='font-size:13px;font-weight:600;margin-top:6px'>{MONEY_NOTE}"
            "</div></div>")


def gauge_html(now_pct: int, after_pct: int, split: tuple[int, int] | None) -> str:
    """The royalty gauge. Only numbers we computed go into this HTML, never anything a visitor typed."""
    tiles = ""
    if split:
        safe, risk = split
        tiles = ("<div style='display:flex;gap:12px;margin:0 0 14px;flex-wrap:wrap'>"
                 "<div style='flex:1 1 180px;background:#FCEDEA;border-radius:8px;padding:10px 14px'>"
                 "<div style='font-size:13px;color:#8a2b1b'>Streams not set up to pay you</div>"
                 f"<div style='font-size:28px;font-weight:600;color:#8a2b1b'>{risk:,}</div></div>"
                 "<div style='flex:1 1 180px;background:#EEF8E6;border-radius:8px;padding:10px 14px'>"
                 "<div style='font-size:13px;color:#2E5E12'>Streams set up to pay you</div>"
                 f"<div style='font-size:28px;font-weight:600;color:#2E5E12'>{safe:,}</div></div></div>"
                 + money_html(risk, safe + risk))
    gain = after_pct - now_pct
    return (tiles +
            "<div style='display:flex;justify-content:space-between;align-items:baseline;color:#002244'>"
            "<span style='font-weight:600'>Royalty Reach</span>"
            f"<span><span style='font-size:26px;font-weight:600'>{after_pct}%</span>"
            + (f" <span style='color:#2E7D12;font-weight:600'>+{gain} pts</span>" if gain else "") + "</span></div>"
            "<div style='height:14px;background:#EEF1F2;border-radius:7px;overflow:hidden;display:flex;margin:6px 0'>"
            f"<div style='width:{now_pct}%;background:#002244'></div>"
            f"<div style='width:{gain}%;background:#69BE28'></div></div>"
            "<div style='font-size:12px;color:#5b6b7a'>Navy: already set up. Green: fixed by actions you've ticked.</div>")


def show_howto() -> None:
    st.markdown(f"**Why it matters.** {HOWTO_WHY}")
    st.markdown(f"**What {APP_NAME} does.** {HOWTO_WHAT}")
    st.markdown("**How to use it.**\n\n" + "\n".join(
        f"{i}. {STEP_ICONS[i - 1]} **{name}.** {text}" for i, (name, text) in enumerate(HOWTO_STEPS, 1)))
    st.markdown("**Tips.**\n\n" + "\n".join(f"- {t}" for t in HOWTO_TIPS))


def show_terms_text() -> None:
    for heading, text in terms_sections(data_through() if not demo else ""):
        st.markdown(f"**{heading}.** {text}")
    st.caption(f"Last updated {TERMS_UPDATED}.")


ss = st.session_state
ss.setdefault("step", 0)
ss.setdefault("songs", [])
ss.setdefault("profile", Profile())
ss.setdefault("answers", [])
ss.setdefault("done", set())
ss.setdefault("reports", None)
ss.setdefault("reports_for", None)
ss.setdefault("consent", False)


def go(step: int) -> None:
    ss.step = max(0, min(step, len(STEPS) - 1))


def answer_radio(label: str, value: str, key: str, help_text: str | None = None) -> str:
    options = [YES, NO, UNSURE]
    choice = st.radio(label, options, index=options.index(value if value in options else UNSURE),
                      format_func=ANSWER_LABELS.get, horizontal=True, key=key, help=help_text)
    return choice


def sync_answers() -> None:
    """Keep one answer record per song, in order."""
    while len(ss.answers) < len(ss.songs):
        ss.answers.append(SongAnswers())
    del ss.answers[len(ss.songs):]


def current_checks(reports):
    """Records that don't agree, for each song (rules only). Uses what the artist copied in Step 3 and the
    names on the Copyright Office record we found."""
    checks = []
    for r, s, a in zip(reports, ss.songs, ss.answers):
        record = (r.song_matches or r.variant_matches or [None])[0]
        c = cross_check(s["title"], s.get("writers", ""), a.songview_writers, a.mlc_writers, a.songview_iswc,
                        a.mlc_iswc, record.names() if record else [])
        checks.append(c)
    return checks


def current_reports():
    key = json.dumps(ss.songs, sort_keys=True, default=str)
    if ss.reports is None or ss.reports_for != key:
        with st.spinner(f"Checking {len(ss.songs)} songs..."):
            ss.reports = check_many(ss.songs)
            ss.coached = explain(ss.reports, get_settings(), session=ss)
            ss.reports_for = key
    return ss.reports


# ---------- Header ----------
st.image(HERO, width="stretch")
st.caption(f"{TAGLINE} {MADE_BY} {DISCLAIMER}")
with st.sidebar:
    st.markdown(f"### 🎶 How {APP_NAME} works")
    for i, (name, text) in enumerate(HOWTO_STEPS):
        here = i == ss.step
        st.markdown(f"{'**' if here else ''}{STEP_ICONS[i]} {i + 1}. {name}{' ← you are here**' if here else ''}"
                    f"  \n<span style='font-size:.85rem'>{text}</span>", unsafe_allow_html=True)
    st.divider()
    st.markdown("**Tips**\n\n" + "\n".join(f"- {t}" for t in HOWTO_TIPS))
    st.divider()
    if st.button("About and Terms", key="terms_open"):
        ss.show_terms = True
with st.spinner("Loading records (the first visit takes a minute)..."):
    demo = using_sample_data()
if demo:
    st.info("Demo mode: searching a small sample of records.")

# ---------- About and Terms page ----------
if ss.get("show_terms"):
    st.header("About and Terms")
    show_terms_text()
    if st.button("← Back to my check", key="terms_close"):
        ss.show_terms = False
        st.rerun()

else:
    st.progress((ss.step + 1) / len(STEPS),
                text=f"{STEP_ICONS[ss.step]} Step {ss.step + 1} of {len(STEPS)}: {STEPS[ss.step]}")

# ---------- Step 1: Your songs ----------
if ss.get("show_terms"):
    pass
elif ss.step == 0:
    st.markdown("Music money is collected in **four places**. Each pays only if you're registered. "
                "See where your songs stand in about 15 minutes.")
    st.html(place_cards_html())
    st.markdown(f"📊 **{MLC_WAITING_SHARE} streaming royalties** at the MLC is still waiting to be matched or "
                f"claimed. ([MLC, 2025]({MLC_WAITING_SOURCE})) Checking your songs is how you find out whether "
                "any of yours are among them.")
    with st.expander("New here? How it works"):
        show_howto()
    st.markdown(
        "**Privacy:** we don't save your songs or answers. Save your checklist to come back later. "
        "Search buttons send the title, and sometimes a writer's name, to the official site you open. "
        "With AI explanations on, titles, writer names, years, countries and check results go to Anthropic's API. "
        f"[Details]({PRIVACY_URL})")
    with st.expander("Read the Terms"):
        show_terms_text()
    if os.environ.get("FEEDBACK_URL", "").startswith("https://"):
        st.markdown(f"Feedback? Use the [private form]({os.environ['FEEDBACK_URL']}). "
                    "Please don't post songs in public GitHub issues.")

    with st.expander("Coming back? Load your saved checklist"):
        saved = st.file_uploader("Your rights_check_checklist.json file", type="json", key="resume_file")
        resume_ok = st.checkbox(CONSENT_LABEL, value=ss.consent, key="resume_consent_box")
        if saved and st.button("Load my checklist", disabled=not resume_ok):
            try:
                songs, profile, answers, done = from_checklist(saved.getvalue().decode("utf-8-sig"))
            except ValueError as e:
                st.error(str(e))
            else:
                ss.songs, ss.profile, ss.answers, ss.done, ss.reports = songs, profile, answers, done, None
                ss.consent = True
                go(3)
                st.rerun()

    with st.expander("Running a workshop?"):
        st.write("Practice with made-up songs, then everyone checks their own.")
        c1, c2 = st.columns(2)
        if c1.button("Try it with sample songs"):
            ss.songs = [dict(s) for s in SAMPLE_SONGS]
            ss.answers, ss.done, ss.reports, ss.profile = [], set(), None, Profile()
            st.rerun()
        c2.download_button("Download the workshop handout", render_handout(), "rights_check_handout.html",
                           "text/html")

    st.subheader("About you")
    ss.for_someone = st.checkbox("I'm checking songs for someone else (an artist, client or co-writer)",
                                 value=ss.get("for_someone", False), key="for_someone_box")
    if ss.for_someone:
        st.caption("Answer the questions below for them, and share the results with them. Only they (or "
                   "their publisher) can register or claim. The results are guidance about what records show, "
                   "not a statement that money is owed to anyone.")
        ss.permission = st.checkbox("They've given me permission to check their songs",
                                    value=ss.get("permission", False), key="permission_box")
    p = ss.profile
    p.writes = st.checkbox("I wrote or co-wrote these songs", value=p.writes)
    p.performs = st.checkbox("I perform on the recordings", value=p.performs)
    p.owns_masters = st.checkbox("I own the recordings (I release my own music)", value=p.owns_masters)
    p.artist_name = st.text_input("Your artist name (optional)", value=p.artist_name, max_chars=200,
                                  help="The name you release music under. Used to set up your searches.").strip()

    st.subheader("Your songs")
    typed, uploaded = st.tabs(["Type your songs", "Upload a list (CSV)"])
    with typed:
        with st.form("add_song", clear_on_submit=True):
            title = st.text_input("Song title", max_chars=200, help="Any language or script, e.g. Hindi.")
            writers = st.text_input("Writers", max_chars=300, placeholder="Your Name; Co-writer Name",
                                    help="Separate names with ;. Any script works: 김민수, अरिजीत सिंह or "
                                         "やまだ たろう match their Latin spellings too.")
            c1, c2 = st.columns(2)
            year = c1.number_input("Year first released", min_value=1800, max_value=datetime.date.today().year, value=None, step=1,
                                   placeholder="e.g. 2024")
            country = c2.text_input("Country first released", value="US", max_chars=60,
                                    help="Songs first released in India, South Korea or Japan also get a "
                                         "check with that country's society (IPRS, KOMCA or JASRAC).")
            added = st.form_submit_button("Add song")
        if added:
            if not title.strip():
                st.warning("Please enter a song title.")
            elif len(ss.songs) >= MAX_SONGS:
                st.warning(f"You can check up to {MAX_SONGS} songs at a time.")
            else:
                if not writers.strip():
                    st.warning("No writers entered. We'll still check the title, but we can't confirm a record "
                               "is yours without them.")
                if any(s["title"].strip().lower() == title.strip().lower() for s in ss.songs):
                    st.info(f"\"{title.strip()}\" is already in your list. Each one is checked on its own.")
                ss.songs.append({"title": title.strip(), "writers": writers.strip(),
                                 "year": int(year) if year else "", "country": country.strip()})
    with uploaded:
        st.download_button("Download the song list template (CSV)", TEMPLATE, "songs_template.csv", "text/csv")
        with st.expander("Lots of songs? Build your list with AI"):
            st.write(BULK_LIST_TIPS)
            st.code(BULK_LIST_PROMPT, language=None)
        upload = st.file_uploader("CSV with columns title, writers, year, country", type="csv")
        if upload and st.button("Add songs from this file"):
            rows = list(csv.DictReader(io.StringIO(upload.getvalue().decode("utf-8-sig"))))
            if not rows or "title" not in rows[0]:
                st.error("The file needs a 'title' column. See the template.")
            else:
                for r in rows[: MAX_SONGS - len(ss.songs)]:
                    if str(r.get("title", "")).strip():
                        y = str(r.get("year") or "").strip()
                        ss.songs.append({"title": r["title"].strip()[:200], "writers": str(r.get("writers") or "")[:300],
                                         "year": int(y) if y.isdigit() else "", "country": str(r.get("country") or "")[:60]})

    if ss.songs:
        st.write(f"**{len(ss.songs)} song{'s' if len(ss.songs) != 1 else ''}:**")
        st.table([{"Title": s["title"], "Writers": s["writers"], "Year": str(s["year"]), "Country": s["country"]}
                  for s in ss.songs])
        b1, b2 = st.columns(2)
        if b1.button("Remove last song"):
            ss.songs.pop()
            st.rerun()
        if b2.button("Clear list"):
            ss.songs.clear()
            st.rerun()
    ss.consent = st.checkbox(f"{CONSENT_LABEL} Check my songs.", value=ss.consent, key="consent_box")
    needs_permission = ss.get("for_someone") and not ss.get("permission")
    if needs_permission:
        st.caption("To check someone else's songs, tick that they've given you permission.")
    if st.button("Next: copyright check →", type="primary",
                 disabled=not (ss.songs and ss.consent) or bool(needs_permission)):
        sync_answers()
        go(1)
        st.rerun()

# ---------- Step 2: Copyright check (automatic) ----------
elif ss.step == 1:
    reports = current_reports()
    coached = ss.get("coached", {})
    st.markdown("**Copyright Office: checked for you.** It doesn't pay, but it's the official public "
                "record of song registrations. Next: the three places that pay you.")
    through = data_through() if not demo else ""
    st.info("**What's automatic:** only this Copyright Office check. "
            + (f"Our copy of its records stops at {through}, so anything registered later won't show here. "
               if through else "This demo uses a small sample of records. ")
            + "The MLC, PRO and SoundExchange checks on the next step are done by you, on their own sites.")
    explained = explanations_for(reports, coached)
    if coached.get("fallback_reason"):
        st.caption("AI explanations aren't available right now, so you're seeing our standard explanations. "
                   "The check results are the same.")
    if coached.get("mode") == "ai":
        st.caption(AI_LABEL)
    for r, c in zip(reports, explained):
        with st.expander(f"{r.title}: {copyright_label(r)}"):
            for w in r.warnings:
                st.warning(w)
            st.markdown(f"**What we found:** {c.get('what_we_found', r.reason)}")
            if c.get("next_step"):
                st.markdown(f"**Next step:** {c['next_step']}")
            records = r.song_matches + r.recording_matches + r.variant_matches
            if records:
                st.caption("Records: " + ", ".join(m.registration_number for m in records[:5]))
            if r.live_check_url:
                st.link_button("Check the live records",
                               copyright_search_url(r.title))
    if proof_cards(reports):
        st.download_button("Download Copyright Office proof cards", render_proof_cards(reports),
                           "copyright_proof_cards.html", "text/html",
                           help="Each record's number, date, claimants and authors on one printable page, for "
                                "correcting or disputing a record. A public record, not proof of ownership.")
    c1, c2 = st.columns(2)
    if c1.button("← Back"):
        go(0)
        st.rerun()
    if c2.button("Next: royalty checks →", type="primary"):
        go(2)
        st.rerun()

# ---------- Step 3: Royalty checks (guided) ----------
elif ss.step == 2:
    sync_answers()
    p = ss.profile
    st.markdown("Each **Search** button opens the official site with your song filled in. Look, then answer. "
                "Not sure? That's fine.")
    st.caption(f"Results open on the official sites. {APP_NAME} never sees them. The link gives "
               "the MLC and Songview your song title and the first writer's name. These three checks aren't "
               "automatic yet: you look yourself up and tell us what you find.")
    if not (p.writes or p.performs or p.owns_masters):
        st.warning("Go back and tick at least one box under \"About you\".")

    if p.writes:
        mlc = PLACES["mlc"]
        st.subheader("🎼 The MLC")
        st.write(mlc.pays)
        st.warning(f"**Notice:** {deadline_notice()}")
        p.mlc_member = answer_radio("Are you an MLC member (or does a publisher register for you)?",
                                    p.mlc_member, "q_mlc_member")
        st.caption("Look for your name as a writer with a share.")
        for i, s in enumerate(ss.songs):
            st.link_button(f"Search the MLC for {s['title']}",
                           mlc_search_url(s["title"], first_writer(s.get("writers", ""))))
            ss.answers[i].mlc = answer_radio(f"Is **{s['title']}** listed with your name and share?",
                                             ss.answers[i].mlc, f"q_mlc_{i}")
        st.link_button("Open the MLC Artist Lookup", LINKS["mlc_artist_lookup"])
        if p.artist_name:
            st.caption("Your artist name to paste:")
            st.code(p.artist_name, language=None)
        p.mlc_lookup_found = answer_radio("Did the lookup show recordings under your name?",
                                          p.mlc_lookup_found, "q_mlc_lookup",
                                          "It lists unmatched recordings from distributors.")
        st.divider()

    if p.performs or p.owns_masters:
        sx = PLACES["soundexchange"]
        st.subheader("📻 SoundExchange")
        st.write(sx.pays)
        st.warning("**Note:** SoundExchange requires you to log in with your credentials to verify.")
        p.sx_registered = answer_radio("Are you registered with SoundExchange?", p.sx_registered, "q_sx_reg")
        st.link_button(sx.search_label, sx.search_url)
        st.caption("This search can't open pre-filled. Paste your artist name:")
        if p.artist_name:
            st.code(p.artist_name, language=None)
        p.sx_unclaimed_found = answer_radio("Is your name on the unclaimed lists?",
                                            p.sx_unclaimed_found, "q_sx_found")
        st.divider()

    if p.writes:
        pro = PLACES["pro"]
        st.subheader("🎙️ Your PRO (ASCAP, BMI, SESAC or GMR)")
        st.write(pro.pays)
        p.pro_member = answer_radio("Are you a member of a PRO?", p.pro_member, "q_pro_member")
        st.caption("Accept BMI's notice to see results. Look for your name as a writer.")
        for i, s in enumerate(ss.songs):
            st.link_button(f"Search Songview for {s['title']}",
                           songview_search_url(s["title"], first_writer(s.get("writers", ""))))
            ss.answers[i].pro = answer_radio(f"Is **{s['title']}** listed with you as a writer?",
                                             ss.answers[i].pro, f"q_pro_{i}")

    home_songs = [(i, s, home_society(s.get("country"))) for i, s in enumerate(ss.songs)]
    home_songs = [(i, s, soc) for i, s, soc in home_songs if soc]
    if p.writes and home_songs:
        st.divider()
        st.subheader("🌏 Your home-country society")
        st.write(PLACES["home"].pays + " Songs first released outside the US are checked there too.")
        for i, s, soc in home_songs:
            st.markdown(f"**{s['title']}** · first released in {soc.country}: **{soc.name}** ({soc.full_name})")
            st.caption(soc.how_to_check)
            st.link_button(soc.url_label, soc.url)
            ss.answers[i].home = answer_radio(f"Is **{s['title']}** registered with {soc.name} with your name?",
                                              ss.answers[i].home, f"q_home_{i}")
        st.info(home_songs[0][2].fit)

    if p.writes:
        st.divider()
        st.subheader("🧾 Do your records agree? (optional)")
        st.write("Copy what Songview and the MLC show for a song, and we'll compare the names, shares and song "
                 "codes with what you entered and with the Copyright Office record. Differences are flagged, "
                 "not judged: you and your co-writers know which is right.")
        reports = current_reports()
        for i, (s, r) in enumerate(zip(ss.songs, reports)):
            a = ss.answers[i]
            with st.expander(f"{s['title']}"):
                record = (r.song_matches or r.variant_matches or [None])[0]
                if record:
                    st.caption(f"Copyright Office record {record.registration_number} names: "
                               + (", ".join(record.names()) or "no names"))
                c1, c2 = st.columns(2)
                a.songview_writers = c1.text_area(
                    "Writers and shares in Songview", a.songview_writers, max_chars=600, key=f"cc_sv_{i}",
                    placeholder="Sam Rivera 50\nJo Park 50", help="One writer per line, share optional.")
                a.songview_iswc = c1.text_input("ISWC in Songview (optional)", a.songview_iswc, max_chars=20,
                                                key=f"cc_sv_iswc_{i}", placeholder="T-034.524.680-1")
                a.mlc_writers = c2.text_area(
                    "Writers and shares at the MLC", a.mlc_writers, max_chars=600, key=f"cc_mlc_{i}",
                    placeholder="Sam Rivera 50\nJo Park 50", help="One writer per line, share optional.")
                a.mlc_iswc = c2.text_input("ISWC at the MLC (optional)", a.mlc_iswc, max_chars=20,
                                           key=f"cc_mlc_iswc_{i}", placeholder="T-034.524.680-1")
                check = current_checks(reports)[i]
                if check.findings:
                    for f in check.findings:
                        st.warning(f"{f.message} {f.fix}")
                    st.caption(DISAGREE_NOTE + f" [Washington Lawyers for the Arts]({LINKS['wla']})")
                elif check.compared:
                    st.success("Everything you copied agrees with your writers list.")

    c1, c2 = st.columns(2)
    if c1.button("← Back"):
        go(1)
        st.rerun()
    if c2.button("Next: your plan →", type="primary"):
        go(3)
        st.rerun()

# ---------- Step 4: Your plan ----------
elif ss.step == 3:
    sync_answers()
    reports = current_reports()
    health = build_health(reports, ss.answers, ss.profile, current_checks(reports))
    ss.health = health
    actions = health.actions
    for a in actions:   # read ticks first, so the gauge above the checkboxes is never one click behind
        if f"done_{a.id}" in ss:
            (ss.done.add if ss[f"done_{a.id}"] else ss.done.discard)(a.id)
    done_n = sum(1 for a in actions if a.id in ss.done)
    reach = royalty_reach(health, ss.done)
    if reach.total:
        with st.container(border=True):
            st.markdown(f"📊 **{MLC_WAITING_SHARE} streaming royalties** at the MLC is still waiting to be matched "
                        f"or claimed. ([MLC, 2025]({MLC_WAITING_SOURCE}))")
            st.markdown(f"💵 About **\\${MLC_HISTORICAL_UNPAID}** in older US streaming royalties (from before 2021) "
                        f"is still waiting to be paid out. ([Music Business Worldwide, Oct 2026]({MLC_HISTORICAL_SOURCE}))")
            streams = st.selectbox(
                "Roughly how many US streams do your songs get a year? (optional)", STREAM_CHOICES,
                format_func=lambda n: "Not sure" if n == 0 else f"About {n:,}",
                index=STREAM_CHOICES.index(ss.get("streams", 0)),
                help="Your distributor's dashboard shows this. It's never stored.")
            ss.streams = streams
            split = stream_split(health, ss.done, streams) if ss.profile.writes else None
            st.html(gauge_html(reach.now_pct, reach.after_pct, split))
            if split:
                st.html(money_rank_html(money_at_stake(health, ss.done, streams)))
            st.caption(REACH_NOTE + " Stream counts are a rough split across your songs.")
    m1, m2, m3 = st.columns(3)
    m1.metric("Songs checked", len(health.songs))
    m2.metric("Things to do", len(actions))
    m3.metric("Done", done_n)
    if any(a.deadline for a in actions):
        st.warning(f"**Notice:** {deadline_notice()}")

    st.subheader("Where each song stands")
    shown = places_shown([s.statuses for s in health.songs])
    st.table([{"Song": s.title, **{PLACES[k].name: f"{STATUS_SYMBOL[s.statuses[k]]} {STATUS_LABEL[s.statuses[k]]}"
                                   for k in shown}} for s in health.songs])

    st.subheader("Your plan")
    by_money = ss.profile.writes and ss.get("streams", 0) > 0 and st.radio(
        "Order my plan by", ["Most urgent first", "Most money at stake first"], horizontal=True,
        key="plan_order") == "Most money at stake first"
    if by_money:
        actions = [g.action for g in money_at_stake(health, set(), ss.streams)] + \
                  [a for a in actions if not a.reach]
    if not actions:
        st.success("All set. Nothing to do.")
    # Green "Completed" box at the bottom right of each plan card (Streamlit adds st-key-<key> to keyed containers).
    st.html("<style>[class*='st-key-done_box_']{background:#EEF8E6;border:2px solid #2E7D32;"
            "border-radius:8px;padding:.35rem .7rem}"
            "[class*='st-key-done_box_'] label p{color:#1B5E20;font-weight:700}</style>")
    for n, a in enumerate(actions, 1):
        with st.container(border=True):
            pts = action_gain(health, ss.done, a.id)
            st.markdown(f"**{n}. {a.title}**" + (f"  :green[+{pts} pts]" if pts > 0 else ""))
            st.caption(PLACES[a.place].name + (" · before April 2027" if a.deadline else ""))
            if a.songs:
                st.write("Songs: " + ", ".join(a.songs))
            for step_text in a.steps:
                st.markdown(f"- {step_text}")
            st.link_button(a.link_label, a.link)
            _, right = st.columns([3, 1])
            with right, st.container(key=f"done_box_{a.id}"):
                checked = st.checkbox("Completed", value=a.id in ss.done, key=f"done_{a.id}")
            (ss.done.add if checked else ss.done.discard)(a.id)
    c1, c2 = st.columns(2)
    if c1.button("← Back to the checks"):
        go(2)
        st.rerun()
    if c2.button("Next: report and save →", type="primary"):
        go(4)
        st.rerun()

# ---------- Step 5: Report and save ----------
else:
    reports = current_reports()
    health = build_health(reports, ss.answers, ss.profile, current_checks(reports))
    st.markdown("**Save both files:** the report to read or print, the checklist to pick up later.")
    st.download_button("Download my Royalty Health Report",
                       render_report(health, ss.done, streams=ss.get("streams", 0) if ss.profile.writes else 0),
                       "royalty_health_report.html", "text/html", type="primary")
    st.caption("Open it in a browser to print or save as PDF.")
    st.download_button("Download my checklist",
                       to_checklist(ss.songs, ss.profile, ss.answers, ss.done),
                       "rights_check_checklist.json", "application/json")
    st.markdown("**What's next:** each organization pays you directly once you're registered. The first "
                "payment can take a few months. Nothing yet? Sign in and check each song is linked to you.")
    if os.environ.get("FEEDBACK_URL", "").startswith("https://"):
        st.markdown(f"Help other artists: [tell us how it went]({os.environ['FEEDBACK_URL']}) (2 minutes).")
    with st.expander("Technical details"):
        st.download_button("Download the Copyright Office results (JSON)",
                           json.dumps({"songs": [r.to_dict() for r in reports], "coach": ss.get("coached", {})},
                                      indent=2), "rights_report.json")
    if st.button("← Back to my plan"):
        go(3)
        st.rerun()

# ---------- Footer, on every page ----------
st.divider()
st.caption(FOOTER + " See About and Terms in the sidebar.")
