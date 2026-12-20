"""The Royalty Health Report and the workshop handout, as self-contained printable HTML.

No scripts, no outside resources: the artist opens the file in any browser and prints it or saves it
as a PDF. Every value from the artist is escaped.
"""

from __future__ import annotations

from datetime import date
from html import escape

from .brand import APP_NAME, NOT_AFFILIATED
from .brand import REACH_NOTE
from .health import MLC_WAITING_SHARE, STATUS_LABEL, STATUS_SYMBOL, HealthReport, royalty_reach, stream_split
from .places import MLC_DEADLINE_SOURCE, PLACES, US_ORDER, copyright_search_url, deadline_notice, places_shown

_CSS = """
body{font-family:Georgia,'Times New Roman',serif;color:#1a1a1a;max-width:52rem;margin:2rem auto;padding:0 1rem;line-height:1.45}
h1{font-size:1.7rem;margin:0 0 .3rem} h2{font-size:1.2rem;margin:1.6rem 0 .5rem;border-bottom:1px solid #ccc;padding-bottom:.2rem}
p,li{font-size:.95rem} .muted{color:#555;font-size:.85rem}
table{border-collapse:collapse;width:100%;font-size:.88rem} th,td{border:1px solid #bbb;padding:.35rem .5rem;text-align:left;vertical-align:top}
th{background:#f2f2f2} td.s{text-align:center;white-space:nowrap}
.notice{border:1px solid #c58b00;background:#fff7e0;padding:.6rem .8rem;margin:1rem 0}
ol.plan>li{margin:.0 0 .9rem} .box{font-family:Arial,sans-serif;margin-right:.3rem}
.link{font-family:Arial,sans-serif;font-size:.8rem;word-break:break-all}
@media print{body{margin:0} .notice{break-inside:avoid} ol.plan>li{break-inside:avoid}}
"""


def _page(title: str, body: str) -> str:
    footer = f"<p class='muted'>{escape(NOT_AFFILIATED.replace('JiyaCues', APP_NAME), quote=False)}</p>"
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{escape(title)}</title>"
            f"<style>{_CSS}</style></head><body>{body}{footer}</body></html>")


def render_report(health: HealthReport, done: set[str] | None = None, artist: str = "",
                  today: date | None = None, streams: int = 0) -> str:
    done = done or set()
    today = today or date.today()
    parts = [f"<h1>Royalty Health Report</h1>"
             f"<p class='muted'>{escape(artist) + ' · ' if artist else ''}Prepared {today:%B %d, %Y} with {APP_NAME}. "
             "Guidance only, not legal advice. Your songs were not stored.</p>"]

    total = len(health.actions)
    finished = sum(1 for a in health.actions if a.id in done)
    parts.append(f"<p><b>{len(health.songs)} song{'s' if len(health.songs) != 1 else ''} checked.</b> "
                 f"{total} action{'s' if total != 1 else ''} in your plan, {finished} done.</p>")
    reach = royalty_reach(health, done)
    if reach.total:
        parts.append(f"<p><b>Royalty Reach: {reach.now_pct}% today</b>"
                     + (f", {reach.after_pct}% with the actions you've ticked off" if reach.fixed else "")
                     + f" (about {reach.reached} of {reach.total} money pipes connected). "
                     f"<span class='muted'>{escape(REACH_NOTE)}</span></p>")
    split = stream_split(health, done, streams)
    if split:
        parts.append(f"<p>Of about {streams:,} US streams a year: <b>{split[1]:,} not set up to pay you</b>, "
                     f"{split[0]:,} set up to pay you (a rough split across your songs).</p>")
    parts.append(f"<p class='muted'>Context: {MLC_WAITING_SHARE} streaming royalties at the MLC is still waiting "
                 "to be matched or claimed (MLC 2025 annual royalty recap).</p>")
    if any(a.deadline for a in health.actions):
        parts.append(f"<div class='notice'><b>Deadline:</b> {escape(deadline_notice(today))} "
                     f"<span class='link'>Source: {escape(MLC_DEADLINE_SOURCE)}</span></div>")

    shown = places_shown([s.statuses for s in health.songs])
    parts.append("<h2>Where each song stands</h2><table><thead><tr><th>Song</th>")
    parts += [f"<th>{escape(PLACES[k].name)}</th>" for k in shown]
    parts.append("</tr></thead><tbody>")
    for s in health.songs:
        parts.append(f"<tr><td>{escape(s.title)}</td>")
        for k in shown:
            v = s.statuses.get(k, "na")
            parts.append(f"<td class='s'>{STATUS_SYMBOL[v]} {escape(STATUS_LABEL[v])}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    parts.append("<p class='muted'>✓ Set up · ✗ Needs action · ? Find out · ○ Optional · – Doesn't apply. "
                 + (f"Copyright Office data covers registrations through {escape(health.data_through)}." if health.data_through else "")
                 + "</p>")

    parts.append("<h2>Your action plan</h2>")
    if not health.actions:
        parts.append("<p>Nothing to do: every place is set up for these songs.</p>")
    else:
        parts.append("<ol class='plan'>")
        for a in health.actions:
            box = "☑" if a.id in done else "☐"
            songs = f"<br><span class='muted'>Songs: {escape(', '.join(a.songs))}</span>" if a.songs else ""
            steps = "".join(f"<li>{escape(st)}</li>" for st in a.steps)
            parts.append(f"<li><span class='box'>{box}</span><b>{escape(a.title)}</b> "
                         f"<span class='muted'>({escape(PLACES[a.place].name)})</span>{songs}"
                         f"<ul>{steps}</ul><span class='link'>{escape(a.link_label)}: {escape(a.link)}</span></li>")
        parts.append("</ol>")

    parts.append("<h2>What each place does</h2><ul>")
    parts += [f"<li><b>{escape(PLACES[k].name)}:</b> {escape(PLACES[k].pays)}</li>" for k in shown]
    parts.append(f"</ul><p class='muted'>{APP_NAME} never collects money or charges a fee. You claim directly "
                 "with each organization. Questions: rightscheck.pilot@gmail.com</p>")
    return _page("Royalty Health Report", "".join(parts))


def render_handout(today: date | None = None) -> str:
    """One page for workshop hosts: the four places and the free searches, no artist data."""
    today = today or date.today()
    parts = ["<h1>Are your songs set up to get paid?</h1>",
             "<p>Music money for independent artists in the US is collected in four places. Each one pays only "
             "if you're registered there. Bring your song titles, co-writers and release years.</p>",
             f"<div class='notice'><b>Deadline:</b> {escape(deadline_notice(today))}</div>",
             "<table><thead><tr><th>Place</th><th>What it does</th><th>Who registers</th><th>Free search</th></tr></thead><tbody>"]
    for k in US_ORDER:
        p = PLACES[k]
        parts.append(f"<tr><td><b>{escape(p.name)}</b></td><td>{escape(p.pays)}</td><td>{escape(p.who)}</td>"
                     f"<td class='link'>{escape(p.search_url)}</td></tr>")
    parts.append("</tbody></table>"
                 "<h2>In the session</h2><ol>"
                 "<li>Open https://rights-check.streamlit.app/ and add your songs.</li>"
                 "<li>Answer the questions for each place, using the free searches.</li>"
                 "<li>Download your Royalty Health Report and your checklist file.</li>"
                 "<li>Do the first action on your plan before you leave.</li></ol>"
                 "<p class='muted'>Free and private: songs aren't stored. Guidance only, not legal advice.</p>")
    return _page(f"{APP_NAME} workshop handout", "".join(parts))


# ---------- Copyright Office proof card (PRD R36) ----------

PROOF_LABEL = ("A copy of public records from the US Copyright Office. It is not proof of ownership and not "
               "legal advice. Check the live record before you rely on it.")
KIND_LABEL = {"song": "Song (musical work)", "recording": "Sound recording", "renewal": "Renewal",
              "other": "Other"}
BASIS_LABEL = {"writer_confirmed": "A writer's name you entered appears on the record.",
               "co_publishers": "Several filings for this title in the same years, usually by the song's publishers.",
               "title_only": "Matched by title only. Please confirm this record is yours.",
               "spelling_variant": "The title is spelled differently. Please confirm this record is yours.",
               "writer_mismatch": "The record names different writers from the ones you entered.",
               "no_writer": "No writer was entered, so this record can't be tied to you.",
               "near_title": "A close title that names a writer you entered. Please check the spelling."}


def proof_cards(reports) -> list:
    """The songs that have at least one Copyright Office record to show."""
    return [r for r in reports if r.song_matches or r.recording_matches or r.variant_matches]


def render_proof_cards(reports, today: date | None = None) -> str:
    """One printable card per matched song: registration number, date, claimants and authors, with the
    live-records link. For an artist correcting or disputing a record. Every value is escaped."""
    today = today or date.today()
    songs = proof_cards(reports)
    through = next((r.data_through for r in reports if r.data_through), "")
    parts = ["<h1>Copyright Office proof cards</h1>",
             f"<p class='muted'>Prepared {today:%B %d, %Y} with {APP_NAME}"
             + (f" from records through {escape(through)}" if through else "") + ".</p>",
             f"<div class='notice'><b>Please note:</b> {escape(PROOF_LABEL)}</div>"]
    if not songs:
        parts.append("<p>No Copyright Office records were found for these songs.</p>")
    for r in songs:
        parts.append("<div class='card'>"
                     f"<h2>{escape(r.title)}</h2><p class='muted'>Writers you entered: "
                     f"{escape(r.writers) or 'none'}" + (f" · first released {r.year}" if r.year else "") + "</p>")
        if r.match_basis in BASIS_LABEL:
            parts.append(f"<p>{escape(BASIS_LABEL[r.match_basis])}</p>")
        rows = ([(m, "") for m in r.song_matches[:3]] + [(m, "") for m in r.recording_matches[:2]]
                + [(m, " (title spelled differently)") for m in r.variant_matches[:2]])
        parts.append("<table><thead><tr><th>Registration number</th><th>Date</th><th>Type</th>"
                     "<th>Title on the record</th><th>Claimants</th><th>Authors</th></tr></thead><tbody>")
        for m, note in rows:
            parts.append(f"<tr><td>{escape(m.registration_number)}</td><td>{escape(m.registration_date)}</td>"
                         f"<td>{escape(KIND_LABEL.get(m.kind, m.kind))}{escape(note)}</td><td>{escape(m.title)}</td>"
                         f"<td>{escape(m.claimant) or '–'}</td>"
                         f"<td>{escape(m.authors) or 'Not in our copy: see the live record'}</td></tr>")
        parts.append("</tbody></table>")
        links = " · ".join(escape(copyright_search_url(m.registration_number)) for m, _ in rows[:3])
        parts.append(f"<p class='link'>Live records: {links}</p></div>")
    parts.append("<p class='muted'>To correct a Copyright Office record, file a supplementary registration: "
                 "https://copyright.gov/eco/help-supplementary.html. For a dispute, Washington Lawyers for the "
                 "Arts (https://thewla.org/) helps artists. Guidance only, not legal advice.</p>")
    page = _page("Copyright Office proof cards", "".join(parts))
    return page.replace("</style>", ".card{border:1px solid #999;padding:.2rem 1rem 1rem;margin:1rem 0;"
                                    "break-inside:avoid}</style>", 1)
