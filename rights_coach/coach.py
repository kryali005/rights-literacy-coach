"""The AI coach: explains a rights health report in plain language.

Facts come from checker.py. Claude only explains them, grounded in the
cited notes in knowledge/. Without an API key the coach falls back to fixed
template text, so the app and the tests still run.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .checker import SongReport
from .config import ROOT, Settings
from .knowledge import Note, allowed_sources, load_notes, topics_for
from .limits import AiLimiter, shared_limiter

BANNED = re.compile(r"\b(you are owed|you're owed|legal advice:|guaranteed|you will receive \$)", re.I)

TEMPLATES = {
    "registered": ("A song registration was found{numbers}.",
                   "Registration is the public record of ownership; collecting royalties is a separate step.",
                   "Check that the song is also registered with the MLC and your PRO so streams can pay you.",
                   "mlc"),
    "possible_match": ("We found registrations with this title, but none clearly names you. Possible match, please confirm.",
                       "Songs often share titles, so a match by title alone isn't proof.",
                       "Search the Copyright Office public records for your name to confirm which record is yours.",
                       "copyright_registration"),
    "renewal_found": ("This song was released before 1978; we found renewal records, not the original registration.",
                      "Older registrations are kept in the Copyright Office's historical records.",
                      "Check the Copyright Office's older records or ask your publisher for the original registration.",
                      "copyright_registration"),
    "public_domain": ("This song is in the US public domain.",
                      "Anyone may record or arrange it; only new material in an arrangement can be protected.",
                      "If you made a new arrangement or recording, you can register your own new material.",
                      "public_domain"),
    "not_found": ("No match found in our copy of the records. Please check the spelling.",
                  "A typo, a missing word or a version tag can hide a real registration, and our copy stops at a "
                  "set date.",
                  "Check the title and writers' spelling, then search the Copyright Office live records. Only if "
                  "it still isn't there, register the song (PA) and recording (SR) you own.",
                  "copyright_registration"),
    "not_found_near": ("No exact match. The closest title in the records is \"{closest}\". Please check the "
                       "spelling.",
                       "A one-letter difference can hide a real registration.",
                       "Check the title's spelling and search the Copyright Office live records before deciding "
                       "the song isn't registered.",
                       "copyright_registration"),
    "possible_match_writers": ("We found a registration with this title{numbers}, but it names different writers. "
                               "It may be someone else's song with the same title.",
                               "Only a record that names you (or your publisher) shows you own the song.",
                               "Check the writers' spelling. Then search the Copyright Office live records for your "
                               "name to see whether your song has its own record.",
                               "copyright_registration"),
    "possible_match_no_writer": ("We found registrations with this title{numbers}, but no writer was entered, so we "
                                 "can't tell whether any is yours.",
                                 "Songs often share titles, so a match by title alone isn't proof.",
                                 "Add the writers' names in step 1 and check again.",
                                 "copyright_registration"),
    "possible_match_near": ("We found a close title that names your writer{numbers}. Please check the spelling.",
                            "A one-letter difference in the title can hide your registration.",
                            "Compare the title on the record with yours, then confirm in the Copyright Office "
                            "live records.",
                            "copyright_registration"),
    "not_found_foreign": ("No US copyright registration was found for this song.",
                          "Songs first released outside the US are protected here without a US registration; "
                          "registration is optional for them.",
                          "Check that the song is registered with your home country's music rights organizations "
                          "(in India, for example, IPRS). Register in the US too if it earns money here.",
                          "foreign_works"),
    "possible_match_variant": ("We found a registration with a similar title spelled differently{numbers}. "
                               "Possible match, please confirm.",
                               "Titles written in Latin letters can be spelled several ways, so this may or may "
                               "not be your song.",
                               "Search the Copyright Office public records for your name to confirm.",
                               "copyright_registration"),
}


def _template_key(report: SongReport) -> str:
    if report.status == "not_found" and not report.us_work:
        return "not_found_foreign"
    if report.status == "not_found" and getattr(report, "closest_title", ""):
        return "not_found_near"
    if report.status == "possible_match":
        return {"spelling_variant": "possible_match_variant", "writer_mismatch": "possible_match_writers",
                "no_writer": "possible_match_no_writer", "near_title": "possible_match_near"
                }.get(report.match_basis, "possible_match")
    return report.status


def _template(report: SongReport, notes: dict[str, Note]) -> dict:
    found, why, step, topic = TEMPLATES[_template_key(report)]
    numbers = ", ".join(m.registration_number for m in (report.song_matches or report.variant_matches)[:3])
    return {
        "title": report.title,
        "what_we_found": found.format(numbers=f" ({numbers})" if numbers else "",
                                      closest=getattr(report, "closest_title", "")),
        "why_it_matters": why,
        "next_step": step,
        "source_url": notes[topic].source,
    }


def explanations_for(reports: list[SongReport], coached: dict) -> list[dict]:
    """The explanation for each report, in the same order. Matched by position, not title, so two songs
    with the same title (one with writers, one without) never swap explanations. When the AI's list
    doesn't line up with the reports, those songs get the standard text."""
    notes = load_notes()
    given = coached.get("songs", []) if coached else []
    out = []
    for i, r in enumerate(reports):
        c = given[i] if i < len(given) and isinstance(given[i], dict) else {}
        out.append(c if c.get("title") == r.title else _template(r, notes))
    return out


def explain_offline(reports: list[SongReport]) -> dict:
    notes = load_notes()
    songs = [_template(r, notes) for r in reports]
    found = sum(r.status == "registered" for r in reports)
    return {"summary": f"We checked {len(reports)} songs; {found} have a song registration we could confirm. "
                       "This is guidance, not legal advice.",
            "songs": songs, "mode": "template"}


def build_prompt(reports: list[SongReport], notes: dict[str, Note]) -> str:
    topics = sorted({t for r in reports for t in topics_for(r)})
    refs = "\n\n".join(f"[{notes[t].title}] source_url: {notes[t].source}\n{notes[t].body}" for t in topics)
    data = [{"title": r.title, "writers": r.writers, "year": r.year, "status": r.status, "reason": r.reason,
             "match_basis": r.match_basis, "warnings": r.warnings, "first_released_in": r.country or "US", "us_work": r.us_work,
             "song_registrations": [m.registration_number for m in r.song_matches[:3]],
             "spelling_variant_registrations": [m.registration_number for m in r.variant_matches[:3]],
             "recording_registrations": [m.registration_number for m in r.recording_matches[:3]]}
            for r in reports]
    return f"<reference_notes>\n{refs}\n</reference_notes>\n\n<report>\n{json.dumps(data, indent=1)}\n</report>"


def check_guardrails(result: dict, sources: set[str]) -> list[str]:
    """Problems that block showing an AI answer; empty list means it passes."""
    problems = []
    for song in result.get("songs", []):
        if song.get("source_url") not in sources:
            problems.append(f"{song.get('title')}: source_url not in the approved notes")
        text = " ".join(str(v) for v in song.values())
        if BANNED.search(text):
            problems.append(f"{song.get('title')}: banned phrase")
    return problems


def ai_enabled() -> bool:
    """AI explanations run only with a key, and the AI_EXPLANATIONS secret can switch them off."""
    if os.environ.get("AI_EXPLANATIONS", "on").strip().lower() in ("off", "false", "0", "no"):
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _fallback(reports: list[SongReport], why: str) -> dict:
    return {**explain_offline(reports), "fallback_reason": why}


def explain(reports: list[SongReport], settings: Settings, session=None, limiter: AiLimiter | None = None) -> dict:
    """AI explanation when an API key is set, limits allow it and guardrails pass; template text otherwise.

    `session` is the visitor's session state (for the per-visitor limit); `limiter` defaults to the
    app-wide one built from config.yaml.
    """
    if not ai_enabled():
        return explain_offline(reports)
    ai = settings.ai
    if len(reports) > ai.max_songs:
        return _fallback(reports, f"more than {ai.max_songs} songs")
    limiter = limiter or shared_limiter(ai.per_session, ai.per_hour, ai.per_day)
    refused = limiter.try_acquire(session)
    if refused:
        return _fallback(reports, refused)
    import anthropic

    notes = load_notes()
    system = (ROOT / "prompts" / f"{settings.prompt_version}.md").read_text(encoding="utf-8")
    client = anthropic.Anthropic(timeout=ai.timeout_seconds, max_retries=ai.max_retries)
    try:
        msg = client.messages.create(
            model=settings.coach_model,
            max_tokens=settings.max_tokens,
            system=system,
            output_config={"effort": ai.effort},
            messages=[{"role": "user", "content": build_prompt(reports, notes)}],
        )
    except anthropic.RateLimitError:
        return _fallback(reports, "Anthropic rate limit")
    except anthropic.APIStatusError as e:  # e.g. spend limit reached, bad key, API down
        return _fallback(reports, f"Anthropic error {e.status_code}")
    except anthropic.APIConnectionError:  # includes timeouts
        return _fallback(reports, "could not reach Anthropic")
    if msg.stop_reason != "end_turn":
        return _fallback(reports, f"AI answer stopped early ({msg.stop_reason})")
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    try:
        result = json.loads(text[text.find("{"): text.rfind("}") + 1])
    except ValueError:
        return _fallback(reports, "AI answer was not valid JSON")
    problems = check_guardrails(result, allowed_sources(notes))
    if problems:
        return _fallback(reports, "; ".join(problems))
    result["mode"] = "ai"
    result["model"] = settings.coach_model
    return result
