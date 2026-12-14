"""The four places where an independent artist's music money is collected or protected in the US.

Every link here is the organization's own page, checked Dec 14, 2026. Text is plain language and
reviewed by hand: nothing here is written by the AI coach.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from urllib.parse import quote, urlencode

# Unclaimed US streaming mechanicals may be shared out by market share from this date.
MLC_MARKET_SHARE_START = date(2027, 4, 1)
MLC_DEADLINE_SOURCE = (
    "https://www.musicbusinessworldwide.com/the-mlc-has-paid-out-more-than-4-2bn-to-songwriters-and-"
    "publishers-to-date-and-will-begin-market-share-distributions-of-unmatched-and-unclaimed-royalties-in-april-2027/"
)


@dataclass(frozen=True)
class Place:
    key: str
    name: str
    pays: str            # one line: what money it handles
    who: str             # who needs to be registered there
    search_url: str
    search_label: str
    how_to_search: str


PLACES = {
    "mlc": Place(
        key="mlc",
        name="The MLC",
        pays="Collects US streaming and download royalties for songwriters (\"mechanical\" royalties).",
        who="Songwriters. Each co-writer who controls their own share registers it.",
        search_url="https://portal.themlc.com/search#work",
        search_label="Open the MLC Public Work Search",
        how_to_search=("Search the song title. If you find it, open it and check that your name is listed as a "
                       "writer with a share."),
    ),
    "pro": Place(
        key="pro",
        name="A PRO (ASCAP, BMI, SESAC or GMR)",
        pays="Collects performance royalties for songwriters: radio, TV, live venues and streaming.",
        who="Songwriters, through one PRO of their choice. Joining BMI or ASCAP is free for songwriters.",
        search_url="https://repertoire.bmi.com/",
        search_label="Open Songview (ASCAP, BMI, SESAC and GMR songs)",
        how_to_search="Search the song title, then check that you appear as a writer on the song.",
    ),
    "soundexchange": Place(
        key="soundexchange",
        name="SoundExchange",
        pays="Collects US digital radio royalties (SiriusXM, Pandora, internet radio) for recording artists and recording owners.",
        who="The performers on a recording and whoever owns the recording (often the artist, when self-released).",
        search_url="https://www.soundexchange.com/what-we-do/for-artists-labels-and-producers/",
        search_label="Check SoundExchange's unclaimed royalties lists",
        how_to_search="Use the search on that page to look up your artist name.",
    ),
    "copyright": Place(
        key="copyright",
        name="US Copyright Office",
        pays="Pays nothing, but keeps the official public record of ownership and lets you take action if your song is copied.",
        who="The owners of the song and of the recording (two separate registrations).",
        search_url="https://publicrecords.copyright.gov/",
        search_label="Open the Copyright Office live records",
        how_to_search="Search the song title, then your name.",
    ),
}

ORDER = ["mlc", "soundexchange", "pro", "copyright"]  # most money and nearest deadline first

LINKS = {
    "mlc_join": "https://www.themlc.com/get-started",
    "mlc_portal": "https://portal.themlc.com/login",
    "mlc_tools": "https://www.themlc.com/tools",
    "mlc_artist_lookup": "https://durp.themlc.com/artist-lookup",
    "pro_join_bmi": "https://www.bmi.com/join",
    "pro_ascap_search": "https://www.ascap.com/ace/",
    "sx_register": "https://www.soundexchange.com/register/",
    "sx_direct": "https://sxdirect.soundexchange.com",
    "co_register": "https://copyright.gov/registration/performing-arts/",
    "co_live": "https://publicrecords.copyright.gov/",
}


def days_until_deadline(today: date | None = None) -> int:
    return (MLC_MARKET_SHARE_START - (today or date.today())).days


def deadline_notice(today: date | None = None) -> str:
    days = days_until_deadline(today)
    when = MLC_MARKET_SHARE_START.strftime("%B %Y")
    if days > 0:
        return (f"From {when} ({days} days from now), unclaimed US streaming royalties held by the MLC may start "
                "to be shared out by market share instead of reaching the songwriter. Registering your songs "
                "with the MLC before then gives your money the best chance of reaching you.")
    return (f"Since {when}, unclaimed US streaming royalties held by the MLC may be shared out by market share. "
            "Registering now still gets you paid for future streams.")


# ---------- Pre-filled searches ----------
# Each official search below accepts the song in its own web address (checked Dec 14, 2026), so one click
# opens the results for that song. The app only builds a link; the artist's browser does the search on the
# organization's own site. Nothing is fetched or scraped by Rights Check.

def first_writer(writers: str) -> str:
    """The first name in a 'Name; Co-writer' list."""
    return next((w.strip() for w in str(writers or "").replace(",", ";").split(";") if w.strip()), "")


def surname(name: str) -> str:
    parts = name.split()
    return parts[-1] if parts else ""


def mlc_search_url(title: str, writer: str = "") -> str:
    """MLC Public Work Search for a title, narrowed to a writer when given (it matches middle initials)."""
    params = {"combinedTitles": title.strip()[:200]}
    if writer.strip():
        params["writerFullNames"] = writer.strip()[:200]
    return "https://portal.themlc.com/search?" + urlencode(params) + "#work"


def songview_search_url(title: str, writer: str = "") -> str:
    """Songview (ASCAP, BMI, SESAC, GMR) for a title, narrowed by the writer's surname when given.

    Songview shows BMI's disclaimer first, then the results."""
    params = {"Main_Search_Text": title.strip()[:200], "Main_Search": "Title",
              "Sub_Search_Text": "", "Sub_Search": "Please Select", "Search_Type": "all", "View_Count": "0"}
    last = surname(writer)
    if last:
        params.update(Sub_Search_Text=last, Sub_Search="Writer/Composer")
    return "https://repertoire.bmi.com/Search/Search?" + urlencode(params)


def copyright_search_url(title: str) -> str:
    """The Copyright Office's live public records, searching the exact title."""
    q = '"' + title.strip()[:200].replace('"', "") + '"'
    return ("https://publicrecords.copyright.gov/search?page_number=1&query=" + quote(q)
            + "&field_type=%22keyword%22&records_per_page=10&sort_field=%22relevancy%22&sort_order=%22asc%22"
            + "&model=%22%22")
