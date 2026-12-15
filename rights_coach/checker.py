"""The rights health check: deterministic rules, no AI.

Facts (is there a registration?) come from code so they are testable and
explainable. The AI coach only explains the result.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date

from rapidfuzz import fuzz

from .config import MatchSettings
from .names import VARIANT, compare_names, is_native_script, split_names
from .normalize import core_title, is_arrangement, norm, surnames, variant_key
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


def _writer_hit(writers: list[str], record: Record, native: list[str] | None = None) -> bool:
    haystack = norm(f"{record.title} {record.claimant} {record.authors}")
    if any(w and len(w) > 2 and w in haystack.split() for w in writers):
        return True
    # Writers typed in another script ("김민수", "अरिजीत सिंह") are compared name by name, so "Kim Min-su"
    # or "Arijit Singh" on the record still counts (PRD R19). Latin-letter names keep the surname rule above.
    if native:
        record_names = split_names(record.claimant) + split_names(record.authors)
        return any(compare_names(w, r) == VARIANT for w in native for r in record_names)
    return False


def score_record(title: str, writers: list[str], record: Record, s: MatchSettings,
                 keep_all: bool = False, native: list[str] | None = None) -> Match | None:
    t_score = fuzz.ratio(norm(title), core_title(record.title))
    if t_score < s.min_title_score and not keep_all:
        return None
    hit = _writer_hit(writers, record, native)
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
    )


def _check_song(
    store: RecordStore,
    title: str,
    writers: str = "",
    year: int | None = None,
    settings: MatchSettings | None = None,
    term_years: int = 95,
    today: date | None = None,
    country: str = "",
) -> SongReport:
    s = settings or MatchSettings()
    names = surnames(writers)
    native = [w for w in split_names(writers) if is_native_script(w)]
    candidates = store.candidates(title)
    matches = [m for r in candidates if (m := score_record(title, names, r, s, native=native))]
    matches.sort(key=lambda m: m.score, reverse=True)

    exact = [m for m in matches if core_title(m.title) == norm(title)]
    songs = [m for m in exact if m.kind == "song" and not m.arrangement]
    recordings = [m for m in exact if m.kind == "recording"]
    renewals = [m for m in exact if m.kind == "renewal"]

    # Spelling variants: same variant key, different exact title. Kept even below the
    # fuzzy cutoff, because "tum hee ho" and "tum hi ho" are only 84% similar.
    key = variant_key(title)
    variants = [m for r in candidates
                if r.kind == "song" and core_title(r.title) != norm(title) and variant_key(core_title(r.title)) == key
                and (m := score_record(title, names, r, s, keep_all=True, native=native)) and not m.arrangement]
    variants.sort(key=lambda m: m.score, reverse=True)
    variant_numbers = {m.registration_number for m in variants}
    others = [m for m in matches if m not in songs + recordings and m.registration_number not in variant_numbers]

    us_work = is_us_work(country)
    report = SongReport(title=title, writers=writers, year=year, status=NOT_FOUND, reason="",
                        country=country.strip(), us_work=us_work,
                        song_matches=songs, recording_matches=recordings,
                        variant_matches=variants, other_matches=others)

    cutoff = public_domain_cutoff(term_years, today)
    if year is not None and year <= cutoff:
        report.status = PUBLIC_DOMAIN
        report.reason = (f"Published in {year}, on or before {cutoff}: the song is in the US public domain. "
                         f"Any registrations found are for later arrangements or recordings.")
        return report

    if year is not None and year < 1978:
        report.status = RENEWAL if renewals else POSSIBLE if songs else NOT_FOUND
        report.match_basis = TITLE_ONLY if songs or renewals else ""
        report.reason = ("Released before 1978. Original registrations from then are not in this data; "
                         + ("renewals were found." if renewals else "check the Copyright Office's older records."))
        return report

    if songs:
        years = [m.registration_date[:4] for m in songs if m.registration_date[:4].isdigit()]
        spread = (int(max(years)) - int(min(years))) if years else 0
        if any(m.writer_confirmed for m in songs):
            report.status, report.match_basis = REGISTERED, WRITER_CONFIRMED
            report.reason = "A song registration matches the title and a writer's name."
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

    report.status = NOT_FOUND
    report.reason = "No song (musical work) registration with this exact title was found."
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
