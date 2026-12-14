"""Razz Matazz (formerly Rights Check): a five-step royalty health check for independent artists.

1 Your songs  2 Copyright check  3 Royalty checks  4 Your plan  5 Report and save

Run locally:  streamlit run app/streamlit_app.py
Hosted:       Streamlit Community Cloud. Optional secrets: RECORDS_URL, ANTHROPIC_API_KEY, FEEDBACK_URL.
Nothing an artist enters is stored: they keep a checklist file to resume later.
"""

from __future__ import annotations

import csv
import io
import json
import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:  # hosted secrets -> environment, before the service layer reads them
    for _key in ("RECORDS_URL", "ANTHROPIC_API_KEY", "FEEDBACK_URL"):
        if _key in st.secrets and not os.environ.get(_key):
            os.environ[_key] = str(st.secrets[_key])
except Exception:
    pass

from rights_coach.brand import (APP_NAME, DISCLAIMER, HOWTO_STEPS, HOWTO_TIPS, HOWTO_WHAT,  # noqa: E402
                                HOWTO_WHY, PLACE_CARDS, TAGLINE)
from rights_coach.coach import explain  # noqa: E402
from rights_coach.health import (  # noqa: E402
    MAX_SONGS, NO, STATUS_LABEL, STATUS_SYMBOL, UNSURE, YES, Profile, SongAnswers, build_health,
    from_checklist, to_checklist,
)
from rights_coach.places import (LINKS, ORDER, PLACES, copyright_search_url, deadline_notice,  # noqa: E402
                                 first_writer, mlc_search_url, songview_search_url)
from rights_coach.report import render_handout, render_report  # noqa: E402
from rights_coach.service import check_many, data_through, get_settings, using_sample_data  # noqa: E402

STEPS = ["Your songs", "Copyright check", "Royalty checks", "Your plan", "Report and save"]
COPYRIGHT_LABELS = {
    "registered": "Registered", "possible_match": "Possible match, please confirm",
    "renewal_found": "Pre-1978: renewal found", "public_domain": "Public domain (US)",
    "not_found": "No registration found",
}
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
        f"padding:.7rem .8rem'><div style='font-weight:700;color:{fg}'>{name}</div>"
        f"<div style='font-size:.88rem;color:#1F1A2E'>{text}</div></div>"
        for name, text, fg, bg in PLACE_CARDS)
    return f"<div style='display:flex;flex-wrap:wrap;gap:.6rem;margin:.4rem 0 1rem'>{cards}</div>"


def show_howto() -> None:
    st.markdown(f"**Why it matters.** {HOWTO_WHY}")
    st.markdown(f"**What {APP_NAME} does.** {HOWTO_WHAT}")
    st.markdown("**How to use it.**\n\n" + "\n".join(
        f"{i}. {STEP_ICONS[i - 1]} **{name}.** {text}" for i, (name, text) in enumerate(HOWTO_STEPS, 1)))
    st.markdown("**Tips.**\n\n" + "\n".join(f"- {t}" for t in HOWTO_TIPS))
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


def current_reports():
    key = json.dumps(ss.songs, sort_keys=True, default=str)
    if ss.reports is None or ss.reports_for != key:
        with st.spinner(f"Checking {len(ss.songs)} songs against Copyright Office records..."):
            ss.reports = check_many(ss.songs)
            ss.coached = explain(ss.reports, get_settings())
            ss.reports_for = key
    return ss.reports


# ---------- Header ----------
st.image(HERO, use_container_width=True)
st.caption(f"{TAGLINE} {DISCLAIMER}")
with st.sidebar:
    st.markdown(f"### 🎶 How {APP_NAME} works")
    for i, (name, text) in enumerate(HOWTO_STEPS):
        here = i == ss.step
        st.markdown(f"{'**' if here else ''}{STEP_ICONS[i]} {i + 1}. {name}{' ← you are here**' if here else ''}"
                    f"  \n<span style='font-size:.85rem'>{text}</span>", unsafe_allow_html=True)
    st.divider()
    st.markdown("**Tips**\n\n" + "\n".join(f"- {t}" for t in HOWTO_TIPS))
with st.spinner("Getting the Copyright Office records ready (the first visit can take a minute)..."):
    demo = using_sample_data()
if demo:
    st.info("Demo mode: searching a small verified sample of Copyright Office records, not the full dataset.")
st.progress((ss.step + 1) / len(STEPS),
            text=f"{STEP_ICONS[ss.step]} Step {ss.step + 1} of {len(STEPS)}: {STEPS[ss.step]}")

# ---------- Step 1: Your songs ----------
if ss.step == 0:
    st.markdown("Music money in the US is collected in **four places**, and each one pays only if you're "
                f"registered there. In about 15 minutes for 10 songs, {APP_NAME} shows where each song stands "
                "and gives you a step-by-step plan to fix the gaps.")
    st.html(place_cards_html())
    with st.expander(f"New here? How {APP_NAME} works (2-minute read)"):
        show_howto()
    st.markdown(
        "**Your privacy:** songs and answers are not stored after you close this page. You download your own "
        "checklist to come back later. If AI explanations are on, song titles and writer names are sent to "
        "Anthropic's API to write them. "
        "[Privacy details](https://github.com/kryali005/rights-literacy-coach/blob/master/PRIVACY.md)")
    if os.environ.get("FEEDBACK_URL", "").startswith("https://"):
        st.markdown(f"Questions or feedback? Use the [private feedback form]({os.environ['FEEDBACK_URL']}). "
                    "Please don't post your songs in GitHub issues, which are public.")

    with st.expander("Coming back? Load your saved checklist"):
        saved = st.file_uploader("Your rights_check_checklist.json file", type="json", key="resume_file")
        if saved and st.button("Load my checklist"):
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
        st.write("Walk a group through the check with made-up songs first, then everyone checks their own.")
        c1, c2 = st.columns(2)
        if c1.button("Try it with sample songs"):
            ss.songs = [dict(s) for s in SAMPLE_SONGS]
            ss.answers, ss.done, ss.reports, ss.profile = [], set(), None, Profile()
            st.rerun()
        c2.download_button("Download the workshop handout", render_handout(), "rights_check_handout.html",
                           "text/html")

    st.subheader("About you")
    p = ss.profile
    p.writes = st.checkbox("I wrote or co-wrote these songs", value=p.writes)
    p.performs = st.checkbox("I perform on the recordings", value=p.performs)
    p.owns_masters = st.checkbox("I own the recordings (I release my own music)", value=p.owns_masters)
    p.artist_name = st.text_input("Your artist name (optional)", value=p.artist_name, max_chars=200,
                                  help="The name you release music under. We use it to set up your searches.").strip()

    st.subheader("Your songs")
    typed, uploaded = st.tabs(["Type your songs", "Upload a list (CSV)"])
    with typed:
        with st.form("add_song", clear_on_submit=True):
            title = st.text_input("Song title", max_chars=200, help="Any language or script, e.g. Hindi.")
            writers = st.text_input("Writers", max_chars=300, placeholder="Your Name; Co-writer Name",
                                    help="Separate names with ;")
            c1, c2 = st.columns(2)
            year = c1.number_input("Year first released", min_value=1800, max_value=2100, value=None, step=1,
                                   placeholder="e.g. 2024")
            country = c2.text_input("Country first released", value="US", max_chars=60)
            added = st.form_submit_button("Add song")
        if added:
            if not title.strip():
                st.warning("Please enter a song title.")
            elif len(ss.songs) >= MAX_SONGS:
                st.warning(f"You can check up to {MAX_SONGS} songs at a time.")
            else:
                ss.songs.append({"title": title.strip(), "writers": writers.strip(),
                                 "year": int(year) if year else "", "country": country.strip()})
    with uploaded:
        st.download_button("Download the song list template (CSV)", TEMPLATE, "songs_template.csv", "text/csv")
        upload = st.file_uploader("CSV with columns title, writers, year, country", type="csv")
        if upload and st.button("Add songs from this file"):
            rows = list(csv.DictReader(io.StringIO(upload.getvalue().decode("utf-8-sig"))))
            if not rows or "title" not in rows[0]:
                st.error("The file needs a 'title' column. Download the template above to see the format.")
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
    ss.consent = st.checkbox("I understand the privacy note above and want to check my songs.", value=ss.consent)
    if st.button("Next: copyright check →", type="primary", disabled=not (ss.songs and ss.consent)):
        sync_answers()
        go(1)
        st.rerun()

# ---------- Step 2: Copyright check (automatic) ----------
elif ss.step == 1:
    reports = current_reports()
    coached = ss.get("coached", {})
    st.markdown("**We've checked the US Copyright Office for you.** It doesn't pay royalties, but it keeps the "
                "official record that you own your songs. Next, you'll check the three places that collect your "
                "money: the MLC, SoundExchange and your PRO.")
    if not demo and data_through():
        st.caption(f"Searching US Copyright Office music registrations through {data_through()}.")
    by_title = {s.get("title"): s for s in coached.get("songs", [])}
    for r in reports:
        with st.expander(f"{r.title}: {COPYRIGHT_LABELS[r.status]}"):
            c = by_title.get(r.title, {})
            st.markdown(f"**What we found:** {c.get('what_we_found', r.reason)}")
            if c.get("next_step"):
                st.markdown(f"**Next step:** {c['next_step']}")
            records = r.song_matches + r.recording_matches + r.variant_matches
            if records:
                st.caption("Records: " + ", ".join(m.registration_number for m in records[:5]))
            if r.live_check_url:
                st.link_button("Search the live Copyright Office records for this song",
                               copyright_search_url(r.title))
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
    st.markdown("We've set up each search for you: every **Search** button opens the official site with your "
                "song and writer name already filled in. Look at the results, then answer here. "
                "\"Not sure\" is fine: your plan will tell you how to find out.")
    st.caption("These organizations don't let other apps search their records for you, so the results open on "
               f"their own sites. {APP_NAME} never sees what they show you.")
    if not (p.writes or p.performs or p.owns_masters):
        st.warning("Go back and tick at least one box under \"About you\": songwriter, performer or recording owner.")

    if p.writes:
        mlc = PLACES["mlc"]
        st.subheader(":violet[🎼 The MLC]")
        st.write(mlc.pays)
        st.warning(deadline_notice())
        p.mlc_member = answer_radio("Are you a member of the MLC (or does a publisher register your songs there)?",
                                    p.mlc_member, "q_mlc_member")
        st.caption("Check that your name is listed as a writer with a share.")
        for i, s in enumerate(ss.songs):
            st.link_button(f"Search the MLC for {s['title']}",
                           mlc_search_url(s["title"], first_writer(s.get("writers", ""))))
            ss.answers[i].mlc = answer_radio(f"Is **{s['title']}** listed in the MLC with your name and share?",
                                             ss.answers[i].mlc, f"q_mlc_{i}")
        st.link_button("Open the MLC Artist Lookup", LINKS["mlc_artist_lookup"])
        if p.artist_name:
            st.caption("Your artist name, ready to paste into the lookup:")
            st.code(p.artist_name, language=None)
        p.mlc_lookup_found = answer_radio("Did the Artist Lookup show recordings under your artist name?",
                                          p.mlc_lookup_found, "q_mlc_lookup",
                                          "It lists unmatched recordings from distributors that take part.")
        st.divider()

    if p.performs or p.owns_masters:
        sx = PLACES["soundexchange"]
        st.subheader(":orange[📻 SoundExchange]")
        st.write(sx.pays)
        p.sx_registered = answer_radio("Are you registered with SoundExchange?", p.sx_registered, "q_sx_reg")
        st.link_button(sx.search_label, sx.search_url)
        st.caption(sx.how_to_search + " SoundExchange's search can't be opened pre-filled, so paste your name in.")
        if p.artist_name:
            st.code(p.artist_name, language=None)
        p.sx_unclaimed_found = answer_radio("Did you find your artist name on SoundExchange's unclaimed lists?",
                                            p.sx_unclaimed_found, "q_sx_found")
        st.divider()

    if p.writes:
        pro = PLACES["pro"]
        st.subheader(":blue[🎙️ Your PRO (ASCAP, BMI, SESAC or GMR)]")
        st.write(pro.pays)
        p.pro_member = answer_radio("Are you a member of a PRO?", p.pro_member, "q_pro_member")
        st.caption("Songview shows a short BMI notice first; accept it to see the results. "
                   "Check that you appear as a writer on the song.")
        for i, s in enumerate(ss.songs):
            st.link_button(f"Search Songview for {s['title']}",
                           songview_search_url(s["title"], first_writer(s.get("writers", ""))))
            ss.answers[i].pro = answer_radio(f"Is **{s['title']}** listed with you as a writer?",
                                             ss.answers[i].pro, f"q_pro_{i}")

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
    health = build_health(reports, ss.answers, ss.profile)
    ss.health = health
    actions = health.actions
    done_n = sum(1 for a in actions if a.id in ss.done)
    m1, m2, m3 = st.columns(3)
    m1.metric("Songs checked", len(health.songs))
    m2.metric("Things to do", len(actions))
    m3.metric("Done", done_n)
    if actions:
        st.progress(done_n / len(actions), text=f"{done_n} of {len(actions)} done")
    if any(a.deadline for a in actions):
        st.warning(deadline_notice())

    st.subheader("Where each song stands")
    st.table([{"Song": s.title, **{PLACES[k].name: f"{STATUS_SYMBOL[s.statuses[k]]} {STATUS_LABEL[s.statuses[k]]}"
                                   for k in ORDER}} for s in health.songs])

    st.subheader("Your plan, most urgent first")
    if not actions:
        st.success("Every place is set up for these songs. Nothing to do.")
    for n, a in enumerate(actions, 1):
        with st.container(border=True):
            checked = st.checkbox(f"**{n}. {a.title}**", value=a.id in ss.done, key=f"done_{a.id}")
            (ss.done.add if checked else ss.done.discard)(a.id)
            st.caption(PLACES[a.place].name + (" · before April 2027" if a.deadline else ""))
            if a.songs:
                st.write("Songs: " + ", ".join(a.songs))
            for step_text in a.steps:
                st.markdown(f"- {step_text}")
            st.link_button(a.link_label, a.link)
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
    health = build_health(reports, ss.answers, ss.profile)
    st.markdown("**Save both files.** The report is to read or print. The checklist lets you come back, "
                "load it on the first step, and tick off what you've done.")
    st.download_button("Download my Royalty Health Report", render_report(health, ss.done),
                       "royalty_health_report.html", "text/html", type="primary")
    st.caption("Open it in your browser, then print it or save it as a PDF.")
    st.download_button("Download my checklist (to come back later)",
                       to_checklist(ss.songs, ss.profile, ss.answers, ss.done),
                       "rights_check_checklist.json", "application/json")
    st.markdown("**What happens next:** each organization pays you directly, on its own schedule, once your "
                "registration is complete. It can take a few months for the first payment. If nothing arrives, "
                "sign in to that organization's site and check that each song and recording is linked to you.")
    if os.environ.get("FEEDBACK_URL", "").startswith("https://"):
        st.markdown(f"Two minutes to help other artists? [Tell us how it went]({os.environ['FEEDBACK_URL']}).")
    with st.expander("Technical details"):
        st.download_button("Download the Copyright Office results (JSON)",
                           json.dumps({"songs": [r.to_dict() for r in reports], "coach": ss.get("coached", {})},
                                      indent=2), "rights_report.json")
    if st.button("← Back to my plan"):
        go(3)
        st.rerun()
