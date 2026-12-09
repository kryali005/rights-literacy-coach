"""Text normalization shared by the loader, the matcher and the tests."""

from __future__ import annotations

import re
import unicodedata

_PUNCT = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")


def norm(text: str | None) -> str:
    """Lowercase, strip accents and punctuation, collapse spaces."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower().replace("&", " and ")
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
