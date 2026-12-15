"""Records that don't agree (PRD R33, guided version): compare what each place shows for one song.

Sources: the writers the artist entered, the Copyright Office record we found (automatic), and what the
artist copies from Songview and the MLC Public Work Search (guided: the app never fetches those sites).
Each difference is listed with the place to correct it. A different name, share or song code is flagged,
never judged right or wrong: only the artist and their co-writers know which is correct.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .names import DIFFERENT, SAME, UNKNOWN, VARIANT, best_match, compare_names, split_names
from .places import LINKS, PLACES

SOURCES = {"songview": "Songview", "mlc": "the MLC", "copyright": "the Copyright Office record"}
FIX = {   # where to correct a record, and the link
    "songview": ("Correct it with your PRO (Songview shows what ASCAP, BMI, SESAC and GMR hold).",
                 PLACES["pro"].search_url, "Open Songview"),
    "mlc": ("Correct it in the MLC Portal, or ask your publisher or administrator to.",
            LINKS["mlc_portal"], "Sign in to the MLC Portal"),
    "copyright": ("A Copyright Office record is changed with a supplementary registration.",
                  LINKS["co_supplementary"], "About supplementary registration"),
}
DISAGREE_NOTE = ("If you and a co-writer disagree about names or shares, Washington Lawyers for the Arts "
                 "offers help to artists.")

_SHARE = re.compile(r"^(?P<name>.*?)[\s:=\-–(]*(?P<share>\d{1,3}(?:[.,]\d{1,3})?)\s*%?\s*\)?\s*$")
_ISWC = re.compile(r"^T-?(\d{3})\.?(\d{3})\.?(\d{3})-?(\d)$", re.I)


@dataclass
class Entry:
    name: str
    share: float | None = None


@dataclass
class Finding:
    place: str          # where the record that differs lives: songview, mlc or copyright
    kind: str           # spelled_differently, missing, extra, shares_total, share_differs, code_differs, code_invalid, cant_compare
    message: str

    @property
    def fix(self) -> str:
        return FIX[self.place][0]


@dataclass
class CrossCheck:
    title: str
    findings: list[Finding] = field(default_factory=list)
    compared: list[str] = field(default_factory=list)   # sources that had something to compare

    def by_place(self, place: str) -> list[Finding]:
        return [f for f in self.findings if f.place == place]


def parse_entries(text: str | None, limit: int = 20) -> list[Entry]:
    """Writer lines as copied from a site: "Sam Rivera 50%", "Jo Park: 50", or just "Sam Rivera".
    One writer per line, or separated by semicolons."""
    out = []
    for line in re.split(r"[\n;]", text or "")[:limit]:
        line = line.strip(" \t,")
        if not line:
            continue
        m = _SHARE.match(line)
        if m and m.group("name").strip():
            share = float(m.group("share").replace(",", "."))
            out.append(Entry(m.group("name").strip(" :-–(")[:120], share if share <= 100 else None))
        else:
            out.append(Entry(line[:120]))
    return out


def iswc_problem(code: str | None) -> str:
    """'' when the ISWC (a song's international code, like T-034.524.680-1) looks right, else why not."""
    code = (code or "").strip().replace(" ", "")
    if not code:
        return ""
    m = _ISWC.match(code)
    if not m:
        return "doesn't look like an ISWC (it should look like T-034.524.680-1)"
    digits = "".join(m.groups()[:3])
    check = (10 - (1 + sum(i * int(d) for i, d in enumerate(digits, 1))) % 10) % 10
    return "" if check == int(m.group(4)) else "its last digit doesn't fit the rest, so it may be mistyped"


def iswc_key(code: str | None) -> str:
    return re.sub(r"[^0-9]", "", code or "")


def _label(place: str, start: bool = False) -> str:
    text = SOURCES[place]
    return text[0].upper() + text[1:] if start else text


def cross_check(title: str, writers: str, songview: str = "", mlc: str = "", songview_iswc: str = "",
                mlc_iswc: str = "", copyright_names: list[str] | None = None) -> CrossCheck:
    """Compare one song's writers, shares and codes across the places. Rules only, no AI."""
    yours = split_names(writers)
    result = CrossCheck(title)
    listed = {"songview": parse_entries(songview), "mlc": parse_entries(mlc)}

    for place in ("songview", "mlc"):
        entries = listed[place]
        if not entries:
            continue
        result.compared.append(place)
        names = [e.name for e in entries]
        for w in yours:
            match, how = best_match(w, names)
            if how == VARIANT:
                result.findings.append(Finding(place, "spelled_differently",
                    f"{_label(place, start=True)} spells \"{w}\" as \"{match}\". It may be the same person; "
                    "the same spelling everywhere helps payments find you."))
            elif how == UNKNOWN:
                result.findings.append(Finding(place, "cant_compare",
                    f"\"{w}\" or a name at {_label(place)} is written in kanji, which can't be compared "
                    "automatically. Please compare them yourself."))
            elif how == DIFFERENT:
                result.findings.append(Finding(place, "missing",
                    f"\"{w}\" isn't listed at {_label(place)}."))
        for e in entries:
            if all(compare_names(e.name, w) == DIFFERENT for w in yours):
                result.findings.append(Finding(place, "extra",
                    f"{_label(place, start=True)} lists \"{e.name}\", who isn't in your writers list."))
        shares = [e.share for e in entries if e.share is not None]
        if shares and len(shares) == len(entries):
            total = round(sum(shares), 2)
            if total > 100.01:
                result.findings.append(Finding(place, "shares_total",
                    f"Shares at {_label(place)} add up to {total:g}%, more than 100%. That usually means "
                    "two claims overlap."))
            elif total < 99.99:
                result.findings.append(Finding(place, "shares_total",
                    f"Shares at {_label(place)} add up to {total:g}%. The other {100 - total:g}% isn't "
                    "listed there, so it may not be claimed."))

    # Shares for the same writer at both places.
    for e in listed["songview"]:
        if e.share is None:
            continue
        match, how = best_match(e.name, [m.name for m in listed["mlc"]])
        other = next((m for m in listed["mlc"] if m.name == match), None)
        if how in (SAME, VARIANT) and other and other.share is not None and abs(other.share - e.share) > 0.01:
            for place in ("songview", "mlc"):
                result.findings.append(Finding(place, "share_differs",
                    f"\"{e.name}\" has {e.share:g}% at Songview but {other.share:g}% at the MLC."))

    # Song codes.
    for place, code in (("songview", songview_iswc), ("mlc", mlc_iswc)):
        problem = iswc_problem(code)
        if problem:
            result.findings.append(Finding(place, "code_invalid",
                f"The song code (ISWC) you copied from {_label(place)}, {code.strip()}, {problem}."))
    if iswc_key(songview_iswc) and iswc_key(mlc_iswc) and iswc_key(songview_iswc) != iswc_key(mlc_iswc):
        for place in ("songview", "mlc"):
            result.findings.append(Finding(place, "code_differs",
                f"Songview and the MLC show different song codes (ISWC) for this song: "
                f"{songview_iswc.strip()} and {mlc_iswc.strip()}."))

    # The Copyright Office record usually names claimants (often publishers), so a writer missing from it
    # isn't flagged. Only a likely misspelling is.
    names = [n for n in (copyright_names or []) if n.strip()]
    if names and yours:
        result.compared.append("copyright")
        for w in yours:
            match, how = best_match(w, names)
            if how == VARIANT:
                result.findings.append(Finding("copyright", "spelled_differently",
                    f"The Copyright Office record spells \"{w}\" as \"{match}\". It may be the same person."))
    return result


__all__ = ["CrossCheck", "Finding", "Entry", "cross_check", "parse_entries", "iswc_problem", "SOURCES", "FIX",
           "DISAGREE_NOTE"]
