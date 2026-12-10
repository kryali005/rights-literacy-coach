"""MCP server: lets Claude Desktop (or any MCP client) use the Rights Literacy Coach.

Local, for Claude Desktop:   python mcp_server/server.py
Hosted, over HTTP:           python mcp_server/server.py --http --port 8000
                             (the endpoint is /mcp)

All tools are read-only: they look up public records and explain them.
Nothing is stored and nothing is submitted anywhere.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.mcpserver import MCPServer  # noqa: E402

from rights_coach.checker import public_domain_cutoff  # noqa: E402
from rights_coach.knowledge import load_notes  # noqa: E402
from rights_coach.service import check, check_many, get_settings, using_sample_data  # noqa: E402

server = MCPServer(
    name="rights-literacy-coach",
    instructions=(
        "Helps independent musicians check US Copyright Office registrations for their songs and learn "
        "what to do next. Results are guidance, not legal advice. When a result is possible_match, ask the "
        "user to confirm. Always share the source_url of any explanation."
    ),
)

NOTE = "Guidance only, not legal advice."


@server.tool(description="Check one song for US copyright registrations. Give the title (any script), the "
                         "writers' names (separated by ';'), and if known the year and the country where it was "
                         "first released.")
def check_song(title: str, writers: str = "", year: int | None = None, country: str = "") -> dict:
    report = check(title, writers, year, country=country).to_dict()
    report["data"] = "sample (verified subset)" if using_sample_data() else "full Copyright Office dataset"
    report["note"] = NOTE
    return report


@server.tool(description="Check up to 200 songs at once. Each item needs title, and optionally writers, year "
                         "and country.")
def check_catalog(songs: list[dict]) -> dict:
    reports = [r.to_dict() for r in check_many(songs)]
    counts: dict[str, int] = {}
    for r in reports:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"counts": counts, "songs": reports, "note": NOTE}


@server.tool(description="Is a song published in a given year in the US public domain today?")
def public_domain_status(year: int) -> dict:
    cutoff = public_domain_cutoff(get_settings().public_domain_term_years)
    return {"year": year, "public_domain": year <= cutoff, "cutoff_year": cutoff,
            "explanation": f"Works published in {cutoff} or earlier are in the US public domain.", "note": NOTE}


@server.tool(description="Explain a music-rights topic in plain language. Topics: copyright_registration, "
                         "two_copyrights, mlc, pro, soundexchange, identifiers, public_domain, foreign_works.")
def explain_topic(topic: str) -> dict:
    notes = load_notes()
    if topic not in notes:
        return {"error": f"Unknown topic. Choose one of: {', '.join(sorted(notes))}"}
    n = notes[topic]
    return {"title": n.title, "explanation": n.body, "source_url": n.source}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--http", action="store_true", help="serve over streamable HTTP instead of stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    a = p.parse_args()
    if a.http:
        server.run("streamable-http", host=a.host, port=a.port, stateless_http=True)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
