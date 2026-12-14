"""The Royalty Health Report and the workshop handout, as self-contained printable HTML.

No scripts, no outside resources: the artist opens the file in any browser and prints it or saves it
as a PDF. Every value from the artist is escaped.
"""

from __future__ import annotations

from datetime import date
from html import escape

from .brand import APP_NAME
from .brand import REACH_NOTE
from .health import MLC_WAITING_SHARE, STATUS_LABEL, STATUS_SYMBOL, HealthReport, royalty_reach, stream_split
from .places import MLC_DEADLINE_SOURCE, ORDER, PLACES, deadline_notice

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
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{escape(title)}</title>"
            f"<style>{_CSS}</style></head><body>{body}</body></html>")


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

    parts.append("<h2>Where each song stands</h2><table><thead><tr><th>Song</th>")
    parts += [f"<th>{escape(PLACES[k].name)}</th>" for k in ORDER]
    parts.append("</tr></thead><tbody>")
    for s in health.songs:
        parts.append(f"<tr><td>{escape(s.title)}</td>")
        for k in ORDER:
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
    parts += [f"<li><b>{escape(PLACES[k].name)}:</b> {escape(PLACES[k].pays)}</li>" for k in ORDER]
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
    for k in ORDER:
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
