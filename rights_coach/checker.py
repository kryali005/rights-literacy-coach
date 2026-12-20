"""The rights health check: deterministic rules, no AI.

Facts (is there a registration?) come from code so they are testable and
explainable. The AI coach only explains the result.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from datetime import date

from rapidfuzz import fuzz

from .config import MatchSettings
from .names import VARIANT, compare_names, is_native_script, split_names
from .normalize import core_title, is_arrangement, norm, strip_version, variant_key, writer_names
from .records import Record, RecordStore

# Statuses the report can give. Keep in sync with evals/test_songs.csv.
REGISTERED = "registered"
POSSIBLE = "possible_match"
RENEWAL = "renewal_found"
PUBLIC_DOMAIN = "public_domain"
NOT_FOUND = "not_found"

# Why a song got its status (the match_basis field).
WRITER_CONFIRMED = "writer_confirmed"   # a writer's surname appears in the record
CO_PUBLISHERS = "co_publishers"         # 2+ exact-title song filings within the year window
TITLE_ONLY = "title_only"               # exact title, but nothing ties it to these writers
SPELLING_VARIANT = "spelling_variant"   # only a differently spelled title matched
WRITER_MISMATCH = "writer_mismatch"     # exact title, but the record names other writers
NO_WRITER = "no_writer"                 # exact title, but no writer was entered to compare
NEAR_TITLE = "near_title"               # a title a letter or two away names a writer you entered

LIVE_RECORDS_URL = "https://publicrecords.copyright.gov/"  # the Office's live search, for confirmation

US_NAMES = {"", "us", "usa", "u s", "u s a", "united states", "united states of america", "america"}


@dataclass
class Match:
    registration_number: str
    title: str
    claimant: str
    registration_date: str
    kind: str
    arrangement: bool
    score: float
    writer_confirmed: bool
    authors: str = ""   # author names on the record, when the data has them
    writer_clash: bool = False  # a writer's surname is on the record, but with a different first name

    def names(self) -> list[str]:
        """Claimant and author names on the record, one per entry."""
        return [n for n in split_names(self.claimant) + split_names(self.authors) if n]


@dataclass
class SongReport:
    title: str
    writers: str
    year: int | None
    status: str
    reason: str
    country: str = ""
    us_work: bool = True
    match_basis: str = ""
    data_through: str = ""      # last registration date the searched data covers ("" = sample/unknown)
    live_check_url: str = ""    # where to confirm against current records, for unclear results
    searched_as: str = ""       # the title searched, when a version tag was dropped ("Creep (Acoustic)" -> "Creep")
    closest_title: str = ""     # nearest title in the records when nothing matched (a possible typo)
    warnings: list[str] = field(default_factory=list)  # problems with what was typed: no writer, a wrong year
    song_matches: list[Match] = field(default_factory=list)
    recording_matches: list[Match] = field(default_factory=list)
    variant_matches: list[Match] = field(default_factory=list)
    other_matches: list[Match] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def public_domain_cutoff(term_years: int, today: date | None = None) -> int:
    """Latest publication year now in the US public domain (works before 1978).

    With a 95-year term, works published in 1930 entered the public domain
    on Jan 1, 2026, so the cutoff is (current year - 96).
    """
    today = today or date.today()
    return today.year - term_years - 1


def is_us_work(country: str | None) -> bool:
    """Blank or a name for the United States counts as a US work."""
    return norm(country) in US_NAMES


# Words that can sit before a surname on a record without being a first name ("music by Jack Norworth").
_NOT_FIRST_NAMES = {"by", "words", "music", "lyrics", "w", "m", "and", "of", "the", "arr", "designee", "publishing",
                    "inc", "llc", "ltd", "co", "corp", "music", "songs", "pwh"}
_COMPANY_WORDS = {"inc", "llc", "ltd", "co", "corp", "corporation", "company", "limited", "gmbh", "sa", "pwh"}


def _record_people(record: Record) -> list[list[str]]:
    """Each name on the record as words, first name first: claimants, authors, and the "/by ..." part of the
    title. "Perry, Steve" becomes ["steve", "perry"]. The title itself is left out, so a word in the title
    ("Eye of the Tiger") never counts as a writer."""
    tail = record.title.split("/", 1)[1] if "/" in record.title else ""
    people = []
    for text in (record.claimant, record.authors, tail):
        for entry in re.split(r";| & | and ", text or ""):
            parts = [norm(p) for p in entry.split(",")]
            if (len(parts) >= 2 and len(parts[0].split()) == 1 and parts[1].split()
                    and parts[1].split()[0].isalpha() and parts[1].split()[0] not in _COMPANY_WORDS):
                words = parts[1].split() + parts[0].split()   # "Perry, Steve" -> steve perry
            else:
                words = parts[0].split() if parts else []
            if words:
                people.append(words)
    return people


def _first_names_clash(mine: str, theirs: str) -> bool:
    """True when two first names are clearly different people (Nancy vs Steve). Initials and short forms
    (Steve / Steven, W / William) don't clash."""
    if len(mine) < 2 or len(theirs) < 2 or theirs in _NOT_FIRST_NAMES:
        return False
    return not (mine.startswith(theirs) or theirs.startswith(mine))


def _writer_hit(writers: list[tuple[str, str]], record: Record, native: list[str] | None = None) -> tuple[bool, bool]:
    """(confirmed, clash): confirmed when a writer's surname is on the record without a different first name
    beside it; clash when the surname is there but with a different first name (Nancy Perry vs Steve Perry)."""
    confirmed = clash = False
    for words in _record_people(record):
        for first, last in writers:
            if not last or len(last) <= 2 or last not in words:
                continue
            i = words.index(last)
            theirs = words[i - 1] if i > 0 else ""
            if first and theirs and _first_names_clash(first, theirs):
                clash = True
            else:
                confirmed = True
    if confirmed:
        return True, False
    # Writers typed in another script ("김민수", "अरिजीत सिंह") are compared name by name, so "Kim Min-su"
    # or "Arijit Singh" on the record still counts (PRD R19). Latin-letter names keep the surname rule above.
    if native:
        record_names = split_names(record.claimant) + split_names(record.authors)
        if any(compare_names(w, r) == VARIANT for w in native for r in record_names):
            return True, False
    return False, clash


def score_record(title: str, writers: list[tuple[str, str]], record: Record, s: MatchSettings,
                 keep_all: bool = False, native: list[str] | None = None) -> Match | None:
    t_score = fuzz.ratio(norm(title), core_title(record.title))
    if t_score < s.min_title_score and not keep_all:
        return None
    hit, clash = _writer_hit(writers, record, native)
    total = t_score * (1 - s.writer_weight) + (100 if hit else 60) * s.writer_weight
    return Match(
        registration_number=record.registration_number,
        title=record.title,
        claimant=record.claimant,
        registration_date=str(record.registration_date)[:10],
        kind=record.kind,
        arrangement=is_arrangement(record.title, record.claimant),
        score=round(total, 1),
        writer_confirmed=hit,
        authors=record.authors,
        writer_clash=clash,
    )


def _max_edits(title: str) -> int:
    """Letters a typo may change: 1 for short titles, up to 3 for long ones."""
    return max(1, min(3, len(norm(title)) // 10))


def _year_problem(year: int | None, today: date) -> str:
    if year is not None and not 1800 <= year <= today.year:
        return (f"The year you entered ({year}) can't be a release year, so we checked the song without it. "
                "Please correct the year.")
    return ""


def _newer_registration(songs: list[Match], year: int) -> Match | None:
    """A registration that looks like the song's own original filing (it names the writer as author or
    claimant, isn't an arrangement or a new edition "/by ..."), dated 1978 or later. If one exists, a pre-1930
    release year probably isn't right."""
    for m in songs:
        if m.writer_confirmed and "/" not in m.title and m.registration_date[:4].isdigit() \
                and int(m.registration_date[:4]) >= max(1978, year + 1):
            return m
    return None


def _check_song(
    store: RecordStore,
    title: str,
    writers: str = "",
    year: int | None = None,
    settings: MatchSettings | None = None,
    term_years: int = 95,
    today: date | None = None,
    country: str = "",
    searched_as: str = "",
) -> SongReport:
    s = settings or MatchSettings()
    today = today or date.today()
    query = searched_as or title
    names = writer_names(writers)
    native = [w for w in split_names(writers) if is_native_script(w)]
    warnings: list[str] = []
    if not names:
        warnings.append("No writer was entered, so we can't tell whether a record is yours. Add the writers' "
                        "names and check again.")
    if problem := _year_problem(year, today):
        warnings.append(problem)
    check_year = None if problem else year

    candidates = store.candidates(query)
    matches = [m for r in candidates if (m := score_record(query, names, r, s, native=native))]
    matches.sort(key=lambda m: m.score, reverse=True)

    exact = [m for m in matches if core_title(m.title) == norm(query)]
    songs = [m for m in exact if m.kind == "song" and not m.arrangement]
    recordings = [m for m in exact if m.kind == "recording"]
    renewals = [m for m in exact if m.kind == "renewal"]

    # Spelling variants: same variant key, different exact title. Kept even below the
    # fuzzy cutoff, because "tum hee ho" and "tum hi ho" are only 84% similar.
    key = variant_key(query)
    variants = [m for r in candidates
                if r.kind == "song" and core_title(r.title) != norm(query) and variant_key(core_title(r.title)) == key
                and (m := score_record(query, names, r, s, keep_all=True, native=native)) and not m.arrangement]
    variants.sort(key=lambda m: m.score, reverse=True)
    variant_numbers = {m.registration_number for m in variants}
    others = [m for m in matches if m not in songs + recordings and m.registration_number not in variant_numbers]

    us_work = is_us_work(country)
    report = SongReport(title=title, writers=writers, year=year, status=NOT_FOUND, reason="",
                        country=country.strip(), us_work=us_work, searched_as=searched_as,
                        song_matches=songs, recording_matches=recordings,
                        variant_matches=variants, other_matches=others, warnings=warnings)

    cutoff = public_domain_cutoff(term_years, today)
    if check_year is not None and check_year <= cutoff:
        newer = _newer_registration(songs, check_year)
        if not newer:
            report.status = PUBLIC_DOMAIN
            report.reason = (f"You entered {check_year} as the release year. Songs published in or before {cutoff} "
                             "are in the US public domain. Any registrations found are for later arrangements or "
                             "recordings. If the year is wrong, correct it and check again.")
            return report
        warnings.append(f"The year you entered ({check_year}) would make this song public domain, but a "
                        f"{newer.registration_date[:4]} registration ({newer.registration_number}) names its "
                        "writer. Please check the year. We haven't treated the song as public domain.")
        check_year = None

    if check_year is not None and check_year < 1978:
        report.status = RENEWAL if renewals else POSSIBLE if songs else NOT_FOUND
        report.match_basis = TITLE_ONLY if songs or renewals else ""
        report.reason = ("Released before 1978. Original registrations from then are not in this data; "
                         + ("renewals were found." if renewals else "check the Copyright Office's older records."))
        return report

    if songs:
        years = [m.registration_date[:4] for m in songs if m.registration_date[:4].isdigit()]
        spread = (int(max(years)) - int(min(years))) if years else 0
        named = [m for m in songs if m.authors] or [m for m in songs if m.writer_clash]
        if any(m.writer_confirmed for m in songs):
            report.status, report.match_basis = REGISTERED, WRITER_CONFIRMED
            report.reason = "A song registration matches the title and a writer's name."
        elif not names:
            report.status, report.match_basis = POSSIBLE, NO_WRITER
            report.reason = (f"{len(songs)} song registration(s) have this title, but no writer was entered, so we "
                             "can't tell whether any is yours. Add the writers and check again.")
        elif named:
            m = named[0]
            listed = m.authors or m.claimant
            report.status, report.match_basis = POSSIBLE, WRITER_MISMATCH
            report.reason = (f"A song registration has this title ({m.registration_number}), but it names "
                             f"{listed}, not the writers you entered. It may be a different song with the same "
                             "title, or a writer's name may be spelled differently. Please check before relying "
                             "on it.")
        elif len(songs) >= 2 and spread <= s.same_work_year_window:
            report.status, report.match_basis = REGISTERED, CO_PUBLISHERS
            when = "in the same year" if spread == 0 else f"within {spread} year(s) of each other"
            report.reason = (f"{len(songs)} song registrations with this exact title were filed {when}, the usual "
                             "sign of one song registered by its publishers (co-publishers, or unpublished then "
                             "published). They name publishers, not writers.")
        elif len(songs) == 1:
            report.status, report.match_basis = POSSIBLE, TITLE_ONLY
            report.reason = (f"One song registration has this exact title, but it names {songs[0].claimant or 'no claimant'}, "
                             "not the writers. Songs often share titles. Please confirm it is yours.")
        else:
            report.status, report.match_basis = POSSIBLE, TITLE_ONLY
            report.reason = (f"Several song registrations share this title, {spread} years apart, "
                             "and none names the writer. Please confirm which one is yours.")
        return report

    if variants:
        report.status, report.match_basis = POSSIBLE, SPELLING_VARIANT
        report.reason = (f"No registration with this exact spelling, but \"{core_title(variants[0].title)}\" "
                         f"({variants[0].registration_number}) may be the same title spelled differently. "
                         "Please confirm whether it is your song.")
        return report

    # A version ("Creep (Acoustic)", "Hello - Live") is the same song: search the plain title.
    plain = strip_version(query)
    if not searched_as and norm(plain) != norm(query):
        again = _check_song(store, title, writers, year, s, term_years, today, country, searched_as=plain)
        if again.status != NOT_FOUND:
            again.reason = (f"We searched for \"{plain}\": a live, acoustic or remixed version is usually the same "
                            "song as the original. " + again.reason)
            return again

    # Typos: a title a letter or two away ("Sweet Dreems" / "Sweet Dreams").
    near = [m for r in store.near_titles(query, _max_edits(query)) if r.kind == "song"
            and (m := score_record(query, names, r, s, keep_all=True, native=native)) and not m.arrangement]
    near.sort(key=lambda m: (not m.writer_confirmed, -m.score))
    if near and near[0].writer_confirmed:
        report.status, report.match_basis = POSSIBLE, NEAR_TITLE
        report.variant_matches = near[:3]
        report.reason = (f"No registration with this exact title, but \"{core_title(near[0].title)}\" "
                         f"({near[0].registration_number}) is a close title and names a writer you entered. "
                         "Please check the spelling of your title.")
        return report

    report.status = NOT_FOUND
    report.reason = "No song (musical work) registration with this exact title was found."
    if near:
        report.closest_title = core_title(near[0].title)
        report.reason += (f" The closest title in the records is \"{report.closest_title}\" "
                          f"({near[0].registration_number}), which doesn't name your writers.")
    report.reason += " Please check the spelling before deciding the song isn't registered."
    if recordings:
        report.reason += " A sound recording registration exists, but the song itself may not be registered."
    if not us_work:
        report.reason += (f" The song was first released outside the US ({report.country}), so US registration "
                          "is optional: it is protected under the law of that country and international treaties.")
    return report


def check_song(store: RecordStore, title: str, writers: str = "", year: int | None = None,
               settings: MatchSettings | None = None, term_years: int = 95, today: date | None = None,
               country: str = "") -> SongReport:
    """Check one song, then say how current the data is and where to confirm unclear results."""
    report = _check_song(store, title, writers, year, settings, term_years, today, country)
    report.data_through = store.data_through()
    if report.status in (NOT_FOUND, POSSIBLE):
        report.live_check_url = LIVE_RECORDS_URL
        if report.data_through:
            report.reason += (f" Our data covers registrations through {report.data_through}; anything registered "
                              "later only shows in the Copyright Office's live records.")
    return report
