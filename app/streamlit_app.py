"""Web app for the pilot: upload a song list, get a rights health report.

Run:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rights_coach.coach import explain  # noqa: E402
from rights_coach.service import check_many, get_settings, using_sample_data  # noqa: E402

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
st.caption("A free learning tool for independent musicians. Guidance only, not legal advice.")

if using_sample_data():
    st.info("Demo mode: searching a small verified sample of Copyright Office records, not the full dataset.")

st.markdown(
    "**What happens to your data:** your song list is checked against public US Copyright Office records "
    "and is not stored after you close this page. If AI explanations are on, your song titles and writer "
    "names are sent to Anthropic's API to write the explanations. See PRIVACY.md."
)
consent = st.checkbox("I understand and want to check my songs.")
st.download_button("Download the song list template (CSV)", TEMPLATE, "songs_template.csv", "text/csv")
upload = st.file_uploader("Upload your song list (CSV with title, writers, year, and optionally the country "
                          "where it was first released). Titles can be in any script, such as Hindi.", type="csv",
                          disabled=not consent)

if upload and consent:
    rows = list(csv.DictReader(io.StringIO(upload.getvalue().decode("utf-8-sig"))))[:200]
    if not rows or "title" not in rows[0]:
        st.error("The file needs a 'title' column. Download the template above to see the format.")
        st.stop()
    with st.spinner(f"Checking {len(rows)} songs..."):
        reports = check_many(rows)
        coached = explain(reports, get_settings())

    st.subheader("Summary")
    st.write(coached.get("summary", ""))
    counts: dict[str, int] = {}
    for r in reports:
        counts[STATUS_LABELS[r.status]] = counts.get(STATUS_LABELS[r.status], 0) + 1
    st.write(counts)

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

    report = {"songs": [r.to_dict() for r in reports], "coach": coached}
    st.download_button("Download my report (JSON)", json.dumps(report, indent=2), "rights_report.json")
    if coached.get("mode") == "template":
        st.caption("Explanations are standard text (AI explanations are off or were held back by a safety check).")
