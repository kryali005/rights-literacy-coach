"""The rights health check: deterministic rules, no AI.

Facts (is there a registration?) come from code so they are testable and
explainable. The AI coach only explains the result.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date

from rapidfuzz import fuzz

from .config import MatchSettings
from .normalize import core_title, is_arrangement, norm, surnames
from .records import Record, RecordStore

# Statuses the report can give. Keep in sync with evals/test_songs.csv.
REGISTERED = "registered"
POSSIBLE = "possible_match"
RENEWAL = "renewal_found"
PUBLIC_DOMAIN = "public_domain"
NOT_FOUND = "not_found"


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


@dataclass
class SongReport:
    title: str
    writers: str
    year: int | None
    status: str
    reason: str
    song_matches: list[Match] = field(default_factory=list)
    recording_matches: list[Match] = field(default_factory=list)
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


def _writer_hit(writers: list[str], record: Record) -> bool:
    haystack = norm(f"{record.title} {record.claimant}")
    return any(w and len(w) > 2 and w in haystack.split() for w in writers)


def score_record(title: str, writers: list[str], record: Record, s: MatchSettings) -> Match | None:
    t_score = fuzz.ratio(norm(title), core_title(record.title))
    if t_score < s.min_title_score:
        return None
    hit = _writer_hit(writers, record)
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
    )


def check_song(
    store: RecordStore,
    title: str,
    writers: str = "",
    year: int | None = None,
    settings: MatchSettings | None = None,
    term_years: int = 95,
    today: date | None = None,
) -> SongReport:
    s = settings or MatchSettings()
    names = surnames(writers)
    matches = [m for r in store.candidates(title) if (m := score_record(title, names, r, s))]
    matches.sort(key=lambda m: m.score, reverse=True)

    exact = [m for m in matches if core_title(m.title) == norm(title)]
    songs = [m for m in exact if m.kind == "song" and not m.arrangement]
    recordings = [m for m in exact if m.kind == "recording"]
    renewals = [m for m in exact if m.kind == "renewal"]
    others = [m for m in matches if m not in songs + recordings]
    report = SongReport(title=title, writers=writers, year=year, status=NOT_FOUND, reason="",
                        song_matches=songs, recording_matches=recordings, other_matches=others)

    cutoff = public_domain_cutoff(term_years, today)
    if year is not None and year <= cutoff:
        report.status = PUBLIC_DOMAIN
        report.reason = (f"Published in {year}, on or before {cutoff}: the song is in the US public domain. "
                         f"Any registrations found are for later arrangements or recordings.")
        return report

    if year is not None and year < 1978:
        report.status = RENEWAL if renewals else POSSIBLE if songs else NOT_FOUND
        report.reason = ("Released before 1978. Original registrations from then are not in this data; "
                         + ("renewals were found." if renewals else "check the Copyright Office's older records."))
        report.other_matches = [m for m in matches if m not in songs + recordings]
        return report

    if not songs:
        report.status = NOT_FOUND
        report.reason = "No song (musical work) registration with this exact title was found."
        if recordings:
            report.reason += " A sound recording registration exists, but the song itself may not be registered."
        return report

    years = [m.registration_date[:4] for m in songs if m.registration_date[:4].isdigit()]
    spread = (int(max(years)) - int(min(years))) if years else 0
    confirmed = any(m.writer_confirmed for m in songs)
    top = songs[0].score

    if confirmed and top >= s.confident_score:
        report.status = REGISTERED
        report.reason = "A song registration matches the title and a writer or claimant name."
    elif spread <= s.same_work_year_window:
        report.status = REGISTERED
        report.reason = ("Song registrations with this exact title were filed close together, "
                         "which usually means co-writers' publishers registering the same song.")
    else:
        report.status = POSSIBLE
        report.reason = (f"Several song registrations share this title, {spread} years apart, "
                         "and none names the writer. Please confirm which one is yours.")
    return report
