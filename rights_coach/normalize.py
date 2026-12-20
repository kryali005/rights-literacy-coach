"""Text normalization shared by the loader, the matcher and the tests."""

from __future__ import annotations

import re

from anyascii import anyascii

_PUNCT = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")


def norm(text: str | None) -> str:
    """Latin letters, lowercase, no accents or punctuation, single spaces.

    Titles in other scripts (Devanagari, Tamil, Gurmukhi, ...) are
    transliterated first, so "तुम ही हो" becomes "tum hi ho".
    """
    if not text:
        return ""
    text = anyascii(text).lower().replace("&", " and ")
    text = _PUNCT.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def core_title(record_title: str | None) -> str:
    """The title part of a Copyright Office title field.

    Records look like "Purple rain /Prince." or
    "Take me out to the ball game /words by Jack Norworth ; arr. by ...".
    The statement of responsibility after "/" is dropped.
    """
    if not record_title:
        return ""
    head = record_title.split("/")[0]
    head = head.split(";")[0]
    return norm(head)


# Spelling variants common when Hindi and other Indian languages are written in
# Latin letters ("Tum Hee Ho" / "Tum Hi Ho", "Pyaar" / "Pyar", "Zindagi" / "Jindagi").
# Applied in order, to whole titles that have already been through norm().
_VARIANT_RULES = [
    (re.compile(r"ee|ii"), "i"),
    (re.compile(r"oo|uu|ou"), "u"),
    (re.compile(r"aa"), "a"),
    (re.compile(r"ph"), "f"),
    (re.compile(r"sh"), "s"),
    (re.compile(r"w"), "v"),
    (re.compile(r"z"), "j"),
    (re.compile(r"q"), "k"),
    (re.compile(r"([kgcjtdpb])h"), r"\1"),   # kh/gh/th/dh/bh written with or without h
    (re.compile(r"([a-z])\1+"), r"\1"),     # doubled letters: "dill" / "dil"
]


def variant_key(text: str | None) -> str:
    """A looser spelling key: two titles with the same key are possible spelling variants."""
    key = norm(text)
    for pattern, repl in _VARIANT_RULES:
        key = pattern.sub(repl, key)
    return key


def surnames(writers: str | None) -> list[str]:
    """Last names from a writer list such as "Kurt Cobain; Dave Grohl"."""
    out: list[str] = []
    for part in re.split(r"[;,]| and | & ", writers or ""):
        part = re.sub(r"\(.*?\)", "", part).strip()
        words = norm(part).split()
        if words:
            out.append(words[-1])
    return out


ARRANGEMENT_MARKERS = (" arr ", " arranged ", "arrangement", " arr.", "accordion", "band arr")


def is_arrangement(record_title: str | None, claimant: str | None) -> bool:
    text = f" {(record_title or '').lower()} {(claimant or '').lower()} "
    return any(marker in text for marker in ARRANGEMENT_MARKERS) or "on arr" in text


# Words that mark a version of a song rather than a different song: "Creep (Acoustic)", "Hello - Live".
_VERSION_WORDS = (r"acoustic|live|remix(?:ed)?|mix|edit|version|demo|instrumental|remaster(?:ed)?|unplugged|extended|"
                  r"radio|explicit|clean|mono|stereo|karaoke|reprise|single|session|stripped|piano|orchestral|"
                  r"feat\.?|ft\.?|featuring")
_VERSION_TAG = re.compile(r"\s*[(\[][^()\[\]]*\b(?:" + _VERSION_WORDS + r")\b[^()\[\]]*[)\]]", re.I)
_VERSION_DASH = re.compile(r"\s+[-–—]\s+[^-–—]*\b(?:" + _VERSION_WORDS + r")\b[^-–—]*$", re.I)


def strip_version(title: str | None) -> str:
    """The song title without version tags: "Creep (Acoustic)" -> "Creep", "Hello - Live at Wembley" -> "Hello".

    Only brackets or a dash part holding a version word are removed, so "Sweet Dreams (Are Made of This)"
    keeps its subtitle.
    """
    text = _VERSION_DASH.sub("", _VERSION_TAG.sub("", title or ""))
    return text.strip() or (title or "").strip()


def writer_names(writers: str | None) -> list[tuple[str, str]]:
    """(first name, surname) for each writer in "Kurt Cobain; Dave Grohl". One-word names have no first name."""
    out: list[tuple[str, str]] = []
    for part in re.split(r"[;,]| and | & ", writers or ""):
        words = norm(re.sub(r"\(.*?\)", "", part)).split()
        if words:
            out.append((words[0] if len(words) > 1 else "", words[-1]))
    return out
