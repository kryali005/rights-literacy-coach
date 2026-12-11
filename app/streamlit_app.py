"""Web app for the pilot: enter songs (or upload a list), get a rights health report.

Run locally:  streamlit run app/streamlit_app.py
Hosted:       Streamlit Community Cloud, main file app/streamlit_app.py. Optional secrets:
              RECORDS_URL (link to records.duckdb) and ANTHROPIC_API_KEY (AI explanations).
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

# Hosted secrets -> environment, before the service layer reads them.
try:
    for _key in ("RECORDS_URL", "ANTHROPIC_API_KEY", "FEEDBACK_URL"):
        if _key in st.secrets and not os.environ.get(_key):
            os.environ[_key] = str(st.secrets[_key])
except Exception:  # no secrets file when running locally
    pass

from rights_coach.coach import explain  # noqa: E402
from rights_coach.service import check_many, data_through, get_settings, using_sample_data  # noqa: E402

MAX_SONGS = 200
STATUS_LABELS = {
    "registered": "Registered",
    "possible_match": "Possible match, please confirm",
    "renewal_found": "Pre-1978: renewal found",
    "public_domain": "Public domain (US)",
    "not_found": "No registration found",
}
TEMPLATE = ("title,writers,year,country\n"
            "My First Song,Your Name; Co-writer Name,2024,US\n"
            "Mera Pehla Geet,Your Name,2025,India\n")

st.set_page_config(page_title="Rights Literacy Coach", page_icon="🎵")
st.title("Rights Literacy Coach")
st.caption("A free 5-minute check for independent musicians: are your songs registered? "
           "Guidance only, not legal advice.")

with st.spinner("Getting the Copyright Office records ready (first visit can take a minute)..."):
    demo = using_sample_data()
if demo:
    st.info("Demo mode: searching a small verified sample of Copyright Office records, not the full dataset.")
elif data_through():
    st.caption(f"Searching US Copyright Office music registrations through {data_through()}. "
               "For anything registered later, use the live-records button on your results.")

st.markdown(
    "**What happens to your data:** your songs are checked against public US Copyright Office records "
    "and are not stored after you close this page. If AI explanations are on, your song titles and writer "
    "names are sent to Anthropic's API to write the explanations. "
    "[Privacy details](https://github.com/kryali005/rights-literacy-coach/blob/master/PRIVACY.md)"
)
if os.environ.get("FEEDBACK_URL", "").startswith("https://"):
    st.markdown(f"Questions or feedback? Use the [private feedback form]({os.environ['FEEDBACK_URL']}). "
                "Please don't post your songs in GitHub issues, which are public.")
consent = st.checkbox("I understand and want to check my songs.")

if "songs" not in st.session_state:
    st.session_state.songs = []
to_check: list[dict] | None = None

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
        added = st.form_submit_button("Add song", disabled=not consent)
    if added:
        if not title.strip():
            st.warning("Please enter a song title.")
        elif len(st.session_state.songs) >= MAX_SONGS:
            st.warning(f"You can check up to {MAX_SONGS} songs at a time.")
        else:
            st.session_state.songs.append({"title": title.strip(), "writers": writers.strip(),
                                           "year": int(year) if year else "", "country": country.strip()})

    songs = st.session_state.songs
    if songs:
        st.write(f"**Your list ({len(songs)} song{'s' if len(songs) != 1 else ''}):** add another above, "
                 "or check them now.")
        st.table([{"Title": s["title"], "Writers": s["writers"], "Year": str(s["year"]), "Country": s["country"]}
                  for s in songs])
        b1, b2, b3 = st.columns(3)
        if b1.button("Check my songs", type="primary", disabled=not consent):
            to_check = list(songs)
        if b2.button("Remove last song"):
            songs.pop()
            st.rerun()
        if b3.button("Clear list"):
            songs.clear()
            st.rerun()
    elif consent:
        st.caption("Add your first song above.")
    else:
        st.caption("Tick the box above to start.")

with uploaded:
    st.download_button("Download the song list template (CSV)", TEMPLATE, "songs_template.csv", "text/csv")
    upload = st.file_uploader("CSV with columns title, writers, year, country", type="csv",
                              disabled=not consent)
    if upload and consent and st.button("Check uploaded list", type="primary"):
        rows = list(csv.DictReader(io.StringIO(upload.getvalue().decode("utf-8-sig"))))[:MAX_SONGS]
        if not rows or "title" not in rows[0]:
            st.error("The file needs a 'title' column. Download the template above to see the format.")
        else:
            to_check = rows

if to_check and consent:
    with st.spinner(f"Checking {len(to_check)} songs..."):
        reports = check_many(to_check)
        coached = explain(reports, get_settings())

    st.subheader("Your results")
    st.write(coached.get("summary", ""))
    counts: dict[str, int] = {}
    for r in reports:
        counts[STATUS_LABELS[r.status]] = counts.get(STATUS_LABELS[r.status], 0) + 1
    st.table([{"Result": k, "Songs": v} for k, v in counts.items()])

    by_title = {s.get("title"): s for s in coached.get("songs", [])}
    for r in reports:
        with st.expander(f"{r.title}: {STATUS_LABELS[r.status]}"):
            c = by_title.get(r.title, {})
            st.markdown(f"**What we found:** {c.get('what_we_found', r.reason)}")
            if c.get("why_it_matters"):
                st.markdown(f"**Why it matters:** {c['why_it_matters']}")
            if c.get("next_step"):
                st.markdown(f"**Next step:** {c['next_step']}  \nSource: {c.get('source_url', '')}")
            records = r.song_matches + r.recording_matches + r.variant_matches
            if records:
                st.caption("Records: " + ", ".join(m.registration_number for m in records[:5]))
            if r.live_check_url:
                st.link_button("Check the live Copyright Office records", r.live_check_url)
                st.caption(f'On that site, search for "{r.title}" and then for your name. '
                           "It includes the newest registrations.")

    report = {"songs": [r.to_dict() for r in reports], "coach": coached}
    st.download_button("Download my report (JSON)", json.dumps(report, indent=2), "rights_report.json")
    if coached.get("mode") == "template":
        st.caption("Explanations are standard text (AI explanations are off or were held back by a safety check).")
