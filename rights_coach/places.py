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
        pays="Pays songwriters for US streams and downloads (mechanical royalties).",
        who="Songwriters. Each co-writer who controls their own share registers it.",
        search_url="https://portal.themlc.com/search#work",
        search_label="Open the MLC Public Work Search",
        how_to_search="Search the song title and check your name is listed as a writer with a share.",
    ),
    "pro": Place(
        key="pro",
        name="A PRO (ASCAP, BMI, SESAC or GMR)",
        pays="Pays songwriters when songs are performed: radio, TV, venues and streaming.",
        who="Songwriters, through one PRO of their choice. Joining BMI or ASCAP is free for songwriters.",
        search_url="https://repertoire.bmi.com/",
        search_label="Open Songview (ASCAP, BMI, SESAC and GMR songs)",
        how_to_search="Search the song title and check you're listed as a writer.",
    ),
    "soundexchange": Place(
        key="soundexchange",
        name="SoundExchange",
        pays="Pays performers and recording owners for US digital radio (SiriusXM, Pandora).",
        who="The performers on a recording and whoever owns the recording (often the artist, when self-released).",
        search_url="https://www.soundexchange.com/what-we-do/for-artists-labels-and-producers/",
        search_label="Check SoundExchange's unclaimed royalties lists",
        how_to_search="Search your artist name on that page.",
    ),
    "copyright": Place(
        key="copyright",
        name="US Copyright Office",
        pays="Pays nothing, but is the official public record of song registrations, and a registration helps you act if a song is copied.",
        who="The owners of the song and of the recording (two separate registrations).",
        search_url="https://publicrecords.copyright.gov/",
        search_label="Open the Copyright Office live records",
        how_to_search="Search the song title, then your name.",
    ),
}

PLACES["home"] = Place(
    key="home",
    name="Home-country society",
    pays="Collects songwriter royalties in the country where the song was first released.",
    who="Songwriters and publishers who are members there (IPRS in India, KOMCA in Korea, JASRAC in Japan).",
    search_url="https://www.iprs.org/",
    search_label="Open your home society's site",
    how_to_search="Check the song is listed with you as a writer.",
)

US_ORDER = ["mlc", "soundexchange", "pro", "copyright"]   # the four US places
ORDER = ["mlc", "soundexchange", "pro", "home", "copyright"]  # most money and nearest deadline first


# ---------- Two-country check (PRD R16): the home society for songs first released abroad ----------

@dataclass(frozen=True)
class HomeSociety:
    key: str
    name: str            # short name, e.g. IPRS
    full_name: str
    country: str
    url: str             # the society's own search or member page
    url_label: str
    how_to_check: str
    fit: str             # how the society and the US places fit together, in plain words


_ONE_SOCIETY = ("Writers usually belong to one performing rights society for the whole world. If you are a "
                "member of {name}, ask {name} before joining a US PRO: through its agreements with societies "
                "abroad, {name} can collect performance royalties earned in the US for its members.")
_MLC_ASK = ("US streaming and download royalties for songwriters are paid by the MLC. Ask {name} or your "
            "publisher whether they register your songs with the MLC; if nobody does, register them yourself.")

HOME_SOCIETIES = {
    "iprs": HomeSociety(
        "iprs", "IPRS", "The Indian Performing Right Society", "India",
        "https://www.iprs.org/", "Open the IPRS site",
        "Sign in to your IPRS member account and check the song is listed with you as a writer. Not a "
        "member? The IPRS site explains how to join.",
        _ONE_SOCIETY.format(name="IPRS") + " " + _MLC_ASK.format(name="IPRS")),
    "komca": HomeSociety(
        "komca", "KOMCA", "Korea Music Copyright Association", "South Korea",
        "https://www.komca.or.kr/foreign2/eng2/K0101.jsp", "Open KOMCA's English pages",
        "Sign in to KOMCA, or ask KOMCA, to check the song is registered with you as a writer.",
        _ONE_SOCIETY.format(name="KOMCA") + " " + _MLC_ASK.format(name="KOMCA")),
    "jasrac": HomeSociety(
        "jasrac", "JASRAC", "Japanese Society for Rights of Authors, Composers and Publishers", "Japan",
        "https://www2.jasrac.or.jp/eJwid/", "Open J-WID, JASRAC's works search",
        "Search the song title in J-WID and check your name is listed as a writer.",
        _ONE_SOCIETY.format(name="JASRAC") + " " + _MLC_ASK.format(name="JASRAC")),
}

_COUNTRY_SOCIETY = {
    "india": "iprs", "bharat": "iprs", "in": "iprs", "ind": "iprs",
    "south korea": "komca", "korea": "komca", "republic of korea": "komca", "korea republic of": "komca",
    "kr": "komca", "kor": "komca", "rok": "komca",
    "japan": "jasrac", "nippon": "jasrac", "nihon": "jasrac", "jp": "jasrac", "jpn": "jasrac",
}


def home_society(country: str | None) -> HomeSociety | None:
    """The home society for a country of first release, for the countries the app supports so far."""
    import re
    key = re.sub(r"[^a-z ]+", " ", (country or "").lower())
    key = " ".join(key.split())
    return HOME_SOCIETIES.get(_COUNTRY_SOCIETY.get(key, ""))


def places_shown(statuses: list[dict[str, str]]) -> list[str]:
    """The places to show as columns: the four US places, plus the home society if any song has one."""
    return [k for k in ORDER if k != "home" or any(s.get("home", "na") != "na" for s in statuses)]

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
    "co_supplementary": "https://copyright.gov/eco/help-supplementary.html",
    "wla": "https://thewla.org/",
}


def days_until_deadline(today: date | None = None) -> int:
    return (MLC_MARKET_SHARE_START - (today or date.today())).days


def deadline_notice(today: date | None = None) -> str:
    days = days_until_deadline(today)
    when = MLC_MARKET_SHARE_START.strftime("%B %Y")
    if days > 0:
        return (f"From {when} ({days} days away), the MLC may share out unclaimed streaming royalties instead "
                "of paying songwriters. Register your songs before then.")
    return (f"Since {when}, the MLC may share out unclaimed streaming royalties. "
            "Register now to get paid for future streams.")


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
