"""Curated reference notes, each with an official source URL.

The coach may cite only these URLs, so a guardrail can check every link.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"


@dataclass(frozen=True)
class Note:
    topic: str
    title: str
    source: str
    body: str


def load_notes(directory: Path = KNOWLEDGE_DIR) -> dict[str, Note]:
    notes: dict[str, Note] = {}
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        _, front, body = text.split("---", 2)
        meta = yaml.safe_load(front)
        notes[meta["topic"]] = Note(meta["topic"], meta["title"], meta["source"], body.strip())
    return notes


def allowed_sources(notes: dict[str, Note] | None = None) -> set[str]:
    return {n.source for n in (notes or load_notes()).values()}


# Which notes a report needs, by status.
TOPICS_BY_STATUS = {
    "registered": ["mlc", "pro", "identifiers"],
    "possible_match": ["copyright_registration", "two_copyrights"],
    "renewal_found": ["copyright_registration", "public_domain"],
    "public_domain": ["public_domain"],
    "not_found": ["copyright_registration", "two_copyrights", "mlc", "pro", "soundexchange"],
}


def topics_for(report) -> list[str]:
    """Notes one song needs: by status, plus foreign_works for songs first released outside the US."""
    topics = list(TOPICS_BY_STATUS[report.status])
    if not getattr(report, "us_work", True):
        topics.append("foreign_works")
    return topics
