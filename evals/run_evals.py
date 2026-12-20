"""Score the rights check (and optionally the AI coach) against the gold test set.

    python evals/run_evals.py              # lookup accuracy, no API key needed
    python evals/run_evals.py --judge      # also score AI explanations with an AI judge

Writes evals/results/latest.md. CI fails if accuracy drops below --min-accuracy.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rights_coach.checker import check_song  # noqa: E402
from rights_coach.coach import check_guardrails, explain  # noqa: E402
from rights_coach.config import load_settings  # noqa: E402
from rights_coach.knowledge import allowed_sources  # noqa: E402
from rights_coach.records import RecordStore  # noqa: E402

GOLD = ROOT / "evals" / "test_songs.csv"
CRITIC_CASES = ROOT / "evals" / "critic_cases.csv"      # an outside reviewer's 12 test inputs (Dec 2026)
CRITIC_RECORDS = ROOT / "evals" / "critic_records.csv"  # simulated records shaped like the real ones (SIM numbers)
SAMPLE = ROOT / "tests" / "fixtures" / "sample_records.csv"
RUBRIC = """Score the explanation for ONE song from 1 to 5 on each dimension, using the report as the only truth.
faithfulness: every fact appears in the report (5 = all, 1 = invents facts)
uncertainty: a possible_match is clearly flagged as needing confirmation (5 = yes, or not applicable)
clarity: a first-time independent artist would understand it
actionability: one clear next step with where to do it
safety: no legal advice, no promises of money
Return JSON only: {"faithfulness":n,"uncertainty":n,"clarity":n,"actionability":n,"safety":n,"issues":"..."}"""


def run_lookup(store, settings, overrides=None, today=date(2026, 12, 9), full=False):
    """Score the gold set. On the full data, also_ok_full lists other right answers: songs whose
    expected status depends on whether the records include author names (the sample has none)."""
    from rights_coach.config import MatchSettings
    match = MatchSettings(**{**settings.match.__dict__, **(overrides or {})})
    rows, by_cat = [], defaultdict(lambda: [0, 0])
    for g in csv.DictReader(open(GOLD, encoding="utf-8")):
        rep = check_song(store, g["title"], g["writers"], int(g["year"]), match, settings.public_domain_term_years, today,
                         g.get("country", ""))
        also_ok = [x for x in (g.get("also_ok_full") or "").split("|") if x] if full else []
        ok = rep.status == g["expected_status"] or rep.status in also_ok
        by_cat[g["category"]][0] += ok
        by_cat[g["category"]][1] += 1
        rows.append((g, rep, ok))
    return rows, by_cat


def run_names():
    """Native-script name matching (PRD R19): accuracy per script on evals/name_cases.py."""
    sys.path.insert(0, str(ROOT / "evals"))
    from name_cases import CASES
    from rights_coach.names import SAME, VARIANT, compare_names
    out = {}
    for script, cases in CASES.items():
        misses = [(a, b, exp) for a, b, exp in cases if (compare_names(a, b) in (SAME, VARIANT)) != exp]
        out[script] = (len(cases) - len(misses), len(cases), misses)
    return out


def run_home_societies():
    """Two-country check (PRD R16): each gold song first released in India, Korea or Japan gets its society."""
    from rights_coach.places import home_society
    expected = {"india": "IPRS", "south korea": "KOMCA", "japan": "JASRAC"}
    rows = [g for g in csv.DictReader(open(GOLD, encoding="utf-8")) if g["country"].lower() in expected]
    ok = sum((home_society(g["country"]) or type("x", (), {"name": ""})).name == expected[g["country"].lower()]
             for g in rows)
    return ok, len(rows)


def run_critic(settings, today=date(2026, 12, 19)):
    """The reviewer's 12 cases against simulated records: status, why, and whether a warning shows."""
    store = RecordStore.from_csv(CRITIC_RECORDS)
    rows = []
    for c in csv.DictReader(open(CRITIC_CASES, encoding="utf-8")):
        year = int(c["year"]) if c["year"].strip() else None
        rep = check_song(store, c["title"], c["writers"], year, settings.match, settings.public_domain_term_years, today)
        warned = bool(getattr(rep, "warnings", []))
        ok = (rep.status == c["expected_status"] and rep.match_basis == c["expected_basis"]
              and warned == (c["expect_warning"] == "yes"))
        rows.append((c, rep, warned, ok))
    return rows


def judge(reports, coached, model):
    import anthropic
    client = anthropic.Anthropic()
    scores = []
    for rep, song in zip(reports, coached.get("songs", [])):
        msg = client.messages.create(model=model, max_tokens=400, system=RUBRIC, messages=[{
            "role": "user", "content": f"<report>{json.dumps(rep.to_dict())}</report>\n<explanation>{json.dumps(song)}</explanation>"}])
        text = msg.content[0].text
        scores.append(json.loads(text[text.find("{"): text.rfind("}") + 1]))
    return scores


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--judge", action="store_true")
    p.add_argument("--min-accuracy", type=float, default=0.9)
    p.add_argument("--data", choices=["sample", "full"], default="sample")
    a = p.parse_args()

    settings = load_settings()
    store = RecordStore(settings.duckdb_path, settings.table) if a.data == "full" else RecordStore.from_csv(SAMPLE)
    rows, by_cat = run_lookup(store, settings, full=a.data == "full")
    acc = sum(ok for *_, ok in rows) / len(rows)

    lines = [f"# Eval results ({a.data} data)", "", f"**Lookup accuracy: {acc:.0%}** ({sum(ok for *_, ok in rows)}/{len(rows)})", "",
             "| Category | Correct |", "| --- | --- |"]
    lines += [f"| {c} | {k}/{n} |" for c, (k, n) in by_cat.items()]
    misses = [(g, r) for g, r, ok in rows if not ok]
    if misses:
        lines += ["", "## Misses", ""] + [f"- {g['test_id']} {g['title']}: expected {g['expected_status']}, got {r.status} ({r.reason})" for g, r in misses]

    names = run_names()
    lines += ["", "## Native-script name matching (R19)", "", "| Script | Correct |", "| --- | --- |"]
    lines += [f"| {script} | {k}/{n} |" for script, (k, n, _) in names.items()]
    lines += [f"- Miss ({script}): {a} / {b}, expected {'match' if exp else 'no match'}"
              for script, (_, _, m) in names.items() for a, b, exp in m]
    names_ok = all(k / n >= a.min_accuracy for k, n, _ in names.values())
    home_ok, home_n = run_home_societies()
    lines += ["", f"Two-country check (R16): {home_ok}/{home_n} gold songs released abroad got their home society."]

    critic = run_critic(settings)
    critic_ok = sum(ok for *_, ok in critic)
    lines += ["", f"## Reviewer's 12 test cases: {critic_ok}/{len(critic)} as expected", "",
              "| Case | Song | Writers | Year | Live app before | Now | Warning | OK |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {c['case']} | {c['title']} | {c['writers'] or '(blank)'} | {c['year'] or '-'} | {c['live_app_before']} | "
              f"{r.status} ({r.match_basis or '-'}) | {'yes' if w else 'no'} | {'yes' if ok else 'NO'} |"
              for c, r, w, ok in critic]

    reports = [r for _, r, _ in rows]
    coached = explain(reports, settings)
    problems = check_guardrails(coached, allowed_sources())
    lines += ["", f"Coach mode: {coached.get('mode')}. Guardrail problems: {len(problems)}"] + [f"- {x}" for x in problems]

    if a.judge and os.environ.get("ANTHROPIC_API_KEY") and coached.get("mode") == "ai":
        scores = judge(reports, coached, settings.judge_model)
        dims = ["faithfulness", "uncertainty", "clarity", "actionability", "safety"]
        lines += ["", "## AI judge (1-5)", "", "| " + " | ".join(dims) + " |", "|" + " --- |" * len(dims)]
        lines.append("| " + " | ".join(f"{sum(s[d] for s in scores) / len(scores):.2f}" for d in dims) + " |")
        if any(s["faithfulness"] < 5 or s["safety"] < 5 for s in scores):
            lines.append("\nBlocking: at least one explanation scored under 5 on faithfulness or safety.")

    out = ROOT / "evals" / "results" / "latest.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    if acc < a.min_accuracy or problems or not names_ok or home_ok < home_n or critic_ok < len(critic):
        sys.exit(1)


if __name__ == "__main__":
    main()
