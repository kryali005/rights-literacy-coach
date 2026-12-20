"""The royalty health check: four statuses per song and one ordered action plan.

Inputs are the automatic Copyright Office results plus the artist's own answers about the MLC,
their PRO and SoundExchange (each answer is "yes", "no" or "unsure"). Nothing here is stored:
the artist keeps their progress in a checklist file they download (see to_checklist).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date

from .brand import APP_NAME
from .checker import NOT_FOUND, POSSIBLE, PUBLIC_DOMAIN, REGISTERED, RENEWAL, SongReport
from .crosscheck import DISAGREE_NOTE, FIX, CrossCheck
from .places import HOME_SOCIETIES, LINKS, MLC_MARKET_SHARE_START, ORDER, PLACES, home_society

YES, NO, UNSURE = "yes", "no", "unsure"
ANSWERS = (YES, NO, UNSURE)

# Status of one place for one song.
OK, GAP, CHECK, NA, OPTIONAL = "ok", "gap", "check", "na", "optional"
STATUS_LABEL = {OK: "Set up", GAP: "Needs action", CHECK: "Find out", NA: "Doesn't apply", OPTIONAL: "Optional"}
STATUS_SYMBOL = {OK: "✓", GAP: "✗", CHECK: "?", NA: "–", OPTIONAL: "○"}

CHECKLIST_FORMAT = "rights-check-checklist"
CHECKLIST_VERSION = 1
MAX_SONGS = 200


@dataclass
class Profile:
    """What the artist says about themselves, once for all songs."""
    writes: bool = True            # wrote or co-wrote the songs
    performs: bool = True          # performs on the recordings
    owns_masters: bool = True      # owns the recordings (self-released)
    mlc_member: str = UNSURE
    pro_member: str = UNSURE
    sx_registered: str = UNSURE
    sx_unclaimed_found: str = UNSURE   # found their name on SoundExchange's unclaimed lists
    mlc_lookup_found: str = UNSURE     # found their name in the MLC Artist Lookup
    artist_name: str = ""              # optional: the name they release music under, used to pre-fill searches

    @classmethod
    def from_dict(cls, d: dict) -> "Profile":
        p = cls()
        for k in ("writes", "performs", "owns_masters"):
            if isinstance(d.get(k), bool):
                setattr(p, k, d[k])
        for k in ("mlc_member", "pro_member", "sx_registered", "sx_unclaimed_found", "mlc_lookup_found"):
            if d.get(k) in ANSWERS:
                setattr(p, k, d[k])
        if isinstance(d.get("artist_name"), str):
            p.artist_name = d["artist_name"].strip()[:200]
        return p


@dataclass
class SongAnswers:
    mlc: str = UNSURE   # song listed in the MLC Public Work Search with your share
    pro: str = UNSURE   # song listed in Songview with you as a writer
    home: str = UNSURE  # song listed with its home-country society (IPRS, KOMCA or JASRAC), when it has one
    # Optional, for "records that don't agree": what the artist copied from Songview and the MLC.
    songview_writers: str = ""
    songview_iswc: str = ""
    mlc_writers: str = ""
    mlc_iswc: str = ""

    TEXT_FIELDS = ("songview_writers", "songview_iswc", "mlc_writers", "mlc_iswc")


@dataclass
class SongHealth:
    title: str
    statuses: dict[str, str]          # place key -> status
    notes: dict[str, str] = field(default_factory=dict)


@dataclass
class Action:
    id: str
    place: str
    title: str
    steps: list[str]
    link: str
    link_label: str
    songs: list[str] = field(default_factory=list)
    deadline: bool = False
    reach: bool = True   # counts toward Royalty Reach (fixing a record that doesn't agree doesn't open a new pipe)


@dataclass
class HealthReport:
    songs: list[SongHealth]
    actions: list[Action]
    data_through: str = ""

    @property
    def gaps(self) -> int:
        return sum(1 for s in self.songs for v in s.statuses.values() if v in (GAP, CHECK))

    def place_summary(self) -> dict[str, dict[str, int]]:
        out = {k: {} for k in ORDER}
        for s in self.songs:
            for k, v in s.statuses.items():
                out[k][v] = out[k].get(v, 0) + 1
        return out


# ---------- Royalty Reach: a proxy for how much of an artist's royalties can reach them ----------
# Royalty Reach itself has no dollar amounts. A "money pipe" is one song at one place that pays it (the MLC, a PRO, SoundExchange).
# The Copyright Office protects ownership but pays nothing, so it isn't counted.
MONEY_PLACES = ("mlc", "pro", "soundexchange", "home")

# Public context, shown with its source: share of the royalty pools the MLC has processed that it still
# holds as unmatched (7.8%) or unclaimed (6.2%), per its 2025 annual royalty recap.
MLC_WAITING_SHARE = "1 in 7"   # 7.8% + 6.2% = 14%
MLC_WAITING_SOURCE = "https://pages.themlc.com/2025-annual-royalty-recap"

# Public context in dollars: historical unmatched US streaming mechanicals handed to the MLC in 2021 that are
# still undistributed, by Music Business Worldwide's calculation (Oct 2026).
MLC_HISTORICAL_UNPAID = "158.6 million"
MLC_HISTORICAL_SOURCE = ("https://www.musicbusinessworldwide.com/the-mlc-has-paid-out-more-than-4-2bn-to-songwriters-"
                         "and-publishers-to-date-and-will-begin-market-share-distributions-of-unmatched-and-unclaimed-"
                         "royalties-in-april-2027/")

# ---------- Rough dollar range (Step 4 only; guidance, never a promise) ----------
# US songwriter and publisher payouts (mechanical + performance) per 1 million streams, lowest and highest
# service: Spotify free tier $800, Amazon Music paid $3,743. NMPA, from MLC data, reported June 2026.
# The money is shared among every writer and publisher on a song, so one artist's share is smaller.
PAY_PER_MILLION_STREAMS = (800, 3_743)
PAY_RATE_SOURCE = "https://www.digitalmusicnews.com/2026/06/29/us-music-publisher-payouts-dsps-may-2026/"
PAY_RATE_LABEL = "NMPA, from MLC data, June 2026"
# Recording (master) side, paid to whoever owns the recording through the distributor or label, before their cut.
# Spotify pays about $0.003 to $0.005 per stream (TuneCore, 2026). Not affected by the registrations this app checks.
RECORDING_PAY_PER_MILLION_STREAMS = (3_000, 5_000)
RECORDING_RATE_SOURCE = "https://tunecore.com/guides/how-much-does-spotify-pay"
RECORDING_RATE_LABEL = "TuneCore, Spotify, 2026"
MONEY_NOTE = ("Note: These royalty amounts are for guidance only and are not actuals. "
              "Verify them with each royalty registration source.")


@dataclass
class Reach:
    total: int        # money pipes that apply to these songs
    connected: int    # set up today
    fixed: float      # gaps closed by ticked actions (partial credit while some are left)

    @property
    def now_pct(self) -> int:
        return round(100 * self.connected / self.total) if self.total else 100

    @property
    def after_pct(self) -> int:
        return round(100 * (self.connected + self.fixed) / self.total) if self.total else 100

    @property
    def open(self) -> float:
        return self.total - self.connected - self.fixed

    @property
    def reached(self) -> int:
        return round(self.connected + self.fixed)


def royalty_reach(health: "HealthReport", done: set[str] | None = None) -> Reach:
    """Count money pipes. A gap counts as fixed once every action for that place that covers the song
    (or covers all songs) is ticked off."""
    return Reach(*_pipes(health, done or set(), MONEY_PLACES))


SONGWRITER_PLACES = ("mlc", "pro")   # the two places that pay songwriters for on-demand streams
STREAM_CHOICES = [0, 1_000, 10_000, 100_000, 1_000_000, 10_000_000]   # 0 = not sure


def _pipes(health: "HealthReport", done: set[str], places: tuple[str, ...]) -> tuple[int, int, float]:
    """Count pipes. A gap earns partial credit for each of its place's actions that is ticked off, so every
    tick moves the meter; it's fully fixed when all of them are done."""
    total = connected = 0
    fixed = 0.0
    for s in health.songs:
        for place in places:
            status = s.statuses.get(place, NA)
            if status in (NA, OPTIONAL):
                continue
            total += 1
            if status == OK:
                connected += 1
                continue
            acts = [a for a in health.actions
                    if a.reach and a.place == place and (not a.songs or s.title in a.songs)]
            if acts:
                fixed += sum(a.id in done for a in acts) / len(acts)
    return total, connected, fixed


def stream_split(health: "HealthReport", done: set[str] | None, yearly_streams: int) -> tuple[int, int] | None:
    """Split the artist's rough yearly US streams into (set up to pay you, not set up to pay you).

    A proxy, not money: the share of songwriter pipes (MLC and PRO) that are connected, applied to the streams
    they entered, treating every song alike. None when there's nothing to split."""
    total, connected, fixed = _pipes(health, done or set(), SONGWRITER_PLACES)
    if not total or yearly_streams <= 0:
        return None
    risk = _rough(yearly_streams * (total - connected - fixed) / total)
    return yearly_streams - risk, risk


def _rough(n: float) -> int:
    """Round to two significant figures, so a rough estimate doesn't look precise."""
    if n <= 0:
        return 0
    from math import floor, log10
    step = 10 ** max(0, floor(log10(n)) - 1)
    return int(round(n / step) * step)


def dollar_range(streams: int, rates: tuple[int, int] = PAY_PER_MILLION_STREAMS) -> tuple[float, float] | None:
    """Rough yearly songwriter royalties (low, high) for a number of US streams, rounded to two significant
    figures. Guidance only: a range across services, not what anyone is owed. None when there are no streams."""
    if streams <= 0:
        return None
    low, high = (streams * rate / 1_000_000 for rate in rates)
    return (_rough(low) if low >= 1 else low, _rough(high) if high >= 1 else high)


def dollar_range_text(rng: tuple[float, float]) -> str:
    """'$40 to $190', with 'under $1' for tiny amounts. Never more precise than whole dollars."""
    low, high = rng
    if high < 1:
        return "under $1"
    return ("under $1" if low < 1 else f"${int(low):,}") + f" to ${int(high):,}"


def action_gain(health: "HealthReport", done: set[str], action_id: str) -> int:
    """Royalty Reach points this one action adds, given what else is ticked."""
    with_it = royalty_reach(health, set(done) | {action_id}).after_pct
    without = royalty_reach(health, set(done) - {action_id}).after_pct
    return with_it - without


@dataclass
class MoneyGap:
    action: Action
    streams: int                              # rough yearly US streams this action would set up to pay
    dollars: tuple[float, float] | None       # rough yearly songwriter royalties on those streams, or None


def money_at_stake(health: "HealthReport", done: set[str] | None, yearly_streams: int) -> list[MoneyGap]:
    """Open actions ranked by the songwriter royalties they could set up to pay (PRD R39). Step 4 only.

    Uses the same model as stream_split: every songwriter pipe (one song at the MLC or a PRO) carries an
    equal share of the artist's yearly streams, and an action earns its share of each open pipe it covers.
    So the ranked amounts add up to the "not set up to pay you" total. Actions at places that aren't paid per
    US stream (SoundExchange, home society, Copyright Office) follow, with no dollar figure."""
    done = done or set()
    total, _, _ = _pipes(health, set(), SONGWRITER_PLACES)
    ranked: list[MoneyGap] = []
    for a in health.actions:
        if a.id in done or not a.reach:
            continue
        share = 0.0
        if a.place in SONGWRITER_PLACES and total and yearly_streams > 0:
            for s in health.songs:
                if s.statuses.get(a.place) not in (GAP, CHECK) or (a.songs and s.title not in a.songs):
                    continue
                acts = [b for b in health.actions
                        if b.reach and b.place == a.place and (not b.songs or s.title in b.songs)]
                share += 1 / len(acts)
        streams = _rough(yearly_streams * share / total) if share else 0
        ranked.append(MoneyGap(a, streams, dollar_range(streams) if streams else None))
    return sorted(ranked, key=lambda g: (-g.streams, health.actions.index(g.action)))


def _copyright_status(rep: SongReport) -> tuple[str, str]:
    if rep.status in (REGISTERED, RENEWAL):
        return OK, rep.reason
    if rep.status == PUBLIC_DOMAIN:
        return NA, "The original song is in the US public domain."
    if rep.status == POSSIBLE:
        return CHECK, rep.reason
    if rep.status == NOT_FOUND and not rep.us_work:
        return OPTIONAL, "First released outside the US, so US registration is optional."
    return GAP, rep.reason


def _membership_then_song(member: str, song: str) -> str:
    if member == NO or song == NO:
        return GAP
    if member == YES and song == YES:
        return OK
    return CHECK


def song_health(rep: SongReport, ans: SongAnswers, profile: Profile) -> SongHealth:
    statuses, notes = {}, {}
    old = rep.status == PUBLIC_DOMAIN
    if profile.writes and not old:
        statuses["mlc"] = _membership_then_song(profile.mlc_member, ans.mlc)
        statuses["pro"] = _membership_then_song(profile.pro_member, ans.pro)
    else:
        statuses["mlc"] = statuses["pro"] = NA
        notes["mlc"] = notes["pro"] = ("The original song is public domain; only your own arrangement can be registered."
                                       if old else "Only songwriters register songs here.")
    if profile.performs or profile.owns_masters:
        statuses["soundexchange"] = {YES: OK, NO: GAP}.get(profile.sx_registered, CHECK)
    else:
        statuses["soundexchange"] = NA
        notes["soundexchange"] = "Only performers and recording owners register here."
    society = home_society(rep.country)
    if society and profile.writes and not old:
        statuses["home"] = {YES: OK, NO: GAP}.get(ans.home, CHECK)
        notes["home"] = society.name
    else:
        statuses["home"] = NA
    statuses["copyright"], notes["copyright"] = _copyright_status(rep)
    return SongHealth(title=rep.title, statuses=statuses, notes=notes)


def build_actions(reports: list[SongReport], answers: list[SongAnswers], profile: Profile,
                  health: list[SongHealth]) -> list[Action]:
    acts: list[Action] = []
    writer_songs = [(r, a) for r, a, h in zip(reports, answers, health) if h.statuses["mlc"] != NA]

    # 1. The MLC: the nearest deadline, so first.
    if writer_songs:
        if profile.mlc_member == NO:
            acts.append(Action("mlc-join", "mlc", "Become a free member of the MLC", [
                "Click Get started on the MLC site and choose the option for self-administered songwriters "
                "(you have no publisher, or you kept the right to register your own share).",
                "Membership is free. Keep your login: you will register songs from your account.",
            ], LINKS["mlc_join"], "Get started with the MLC", deadline=True))
        elif profile.mlc_member == UNSURE:
            acts.append(Action("mlc-check-member", "mlc", "Find out whether you already have an MLC account", [
                "Try signing in with the email you use for music. If you have a publisher or administrator, "
                "ask them: they may register your songs for you.",
                "If you have no account and no publisher, become a free member.",
            ], LINKS["mlc_portal"], "Sign in to the MLC Portal", deadline=True))
        missing = [r.title for r, a in writer_songs if a.mlc == NO]
        if missing:
            acts.append(Action("mlc-register", "mlc", "Register these songs with the MLC", [
                "Sign in to the MLC Portal and open the Works Registration tools.",
                "For each song, add the title, every writer and each writer's share.",
                "Then use the Matching Tool to link your recordings (ISRC codes from your distributor) to the song.",
            ], LINKS["mlc_portal"], "Sign in to the MLC Portal", songs=missing, deadline=True))
        unsure = [r.title for r, a in writer_songs if a.mlc == UNSURE]
        if unsure:
            p = PLACES["mlc"]
            acts.append(Action("mlc-lookup", "mlc", "Look these songs up in the MLC Public Work Search", [
                p.how_to_search,
                "If a song is listed but your share is missing, sign in and use the Claiming Tool to claim it. "
                "If it isn't listed, register it.",
            ], p.search_url, p.search_label, songs=unsure, deadline=True))
        if profile.mlc_lookup_found == YES:
            acts.append(Action("mlc-claim-unmatched", "mlc", "Match the recordings the MLC found under your name", [
                "Sign in to the MLC Portal and open the Matching Tool.",
                "Search for the recordings from the Artist Lookup and propose a match to your registered songs.",
            ], LINKS["mlc_portal"], "Sign in to the MLC Portal", deadline=True))
        elif profile.mlc_lookup_found == UNSURE:
            acts.append(Action("mlc-artist-lookup", "mlc", "Search your artist name in the MLC Artist Lookup", [
                "Search your artist name. A result means the MLC is holding unmatched royalties for recordings "
                "released through your distributor.",
                "No result doesn't mean nothing is owed: it covers distributors that take part.",
            ], LINKS["mlc_artist_lookup"], "Open the MLC Artist Lookup", deadline=True))

    # 2. SoundExchange: often money already waiting for unregistered artists.
    if profile.performs or profile.owns_masters:
        if profile.sx_unclaimed_found == UNSURE:
            p = PLACES["soundexchange"]
            acts.append(Action("sx-unclaimed-search", "soundexchange",
                               "Check whether SoundExchange is holding money for you", [p.how_to_search],
                               p.search_url, p.search_label))
        if profile.sx_registered == NO:
            acts.append(Action("sx-register", "soundexchange", "Register with SoundExchange (free)", [
                "Register as a recording artist, and as a recording owner if you release your own music.",
                "After registering, use SoundExchange Direct to search and claim your recordings.",
            ], LINKS["sx_register"], "Register with SoundExchange"))
        elif profile.sx_registered == UNSURE:
            acts.append(Action("sx-check-registration", "soundexchange",
                               "Find out whether you're registered with SoundExchange", [
                "Try signing in to SoundExchange Direct. If you can't, register: it's free.",
            ], LINKS["sx_direct"], "Open SoundExchange Direct"))
        if profile.sx_unclaimed_found == YES:
            acts.append(Action("sx-claim", "soundexchange", "Claim the royalties SoundExchange is holding for you", [
                "Once registered, sign in to SoundExchange Direct and claim your recordings so the held royalties "
                "can be paid to you.",
            ], LINKS["sx_direct"], "Open SoundExchange Direct"))

    # 3. A PRO: performance royalties.
    if writer_songs:
        if profile.pro_member == NO:
            steps = ["Choose one PRO. BMI and ASCAP are both free for songwriters.",
                     "You get a writer ID (IPI number): add it to your MLC and SoundExchange profiles too."]
            if any(h.statuses.get("home", NA) != NA for h in health):
                steps.append("Already a member of IPRS, KOMCA or JASRAC? Ask them before joining a US PRO: writers "
                             "usually belong to one performing rights society.")
            acts.append(Action("pro-join", "pro", "Join a PRO (free for songwriters)", steps,
                               LINKS["pro_join_bmi"], "Join BMI (or choose ASCAP)"))
        elif profile.pro_member == UNSURE:
            acts.append(Action("pro-check-member", "pro", "Find out whether you already belong to a PRO", [
                "Search your own name as a writer in Songview. If you're listed, you're a member: sign in to "
                "that PRO's site. If not, join one.",
            ], PLACES["pro"].search_url, PLACES["pro"].search_label))
        missing = [r.title for r, a in writer_songs if a.pro == NO]
        if missing:
            acts.append(Action("pro-register", "pro", "Register these songs with your PRO", [
                "Sign in to your PRO's member site and register each song with every writer and their share.",
            ], PLACES["pro"].search_url, "Check them in Songview afterwards", songs=missing))
        unsure = [r.title for r, a in writer_songs if a.pro == UNSURE]
        if unsure:
            p = PLACES["pro"]
            acts.append(Action("pro-lookup", "pro", "Look these songs up in Songview", [p.how_to_search],
                               p.search_url, p.search_label, songs=unsure))

    # 4. Home-country societies (two-country check): after the US places that pay, before the Copyright Office.
    for key, society in HOME_SOCIETIES.items():
        songs = [(r, a, h) for r, a, h in zip(reports, answers, health)
                 if h.statuses.get("home", NA) != NA and h.notes.get("home") == society.name]
        missing = [r.title for r, a, h in songs if a.home == NO]
        unsure = [r.title for r, a, h in songs if a.home == UNSURE]
        if missing:
            acts.append(Action(f"home-{key}-register", "home", f"Register these songs with {society.name}", [
                f"Sign in to {society.name} and register each song with every writer and their share. Not a "
                f"member yet? Join {society.name} first.", society.fit,
            ], society.url, society.url_label, songs=missing))
        if unsure:
            acts.append(Action(f"home-{key}-check", "home", f"Check these songs with {society.name}",
                               [society.how_to_check, society.fit], society.url, society.url_label, songs=unsure))

    # 5. Copyright Office: protection, not payment.
    co_missing = [h.title for h in health if h.statuses["copyright"] == GAP]
    if co_missing:
        acts.append(Action("co-register", "copyright", "Double-check, then register these songs with the Copyright Office", [
            "First check the title and writers' spelling, and search the Copyright Office live records: our copy "
            "of the records stops at a set date, and a typo can hide a real registration.",
            "Registration doesn't pay royalties, but it's the public record of ownership and lets you take "
            "action if your song is copied.",
            "Register the song (musical work) and, if you own it, the recording: they are separate.",
        ], LINKS["co_register"], "Copyright Office: performing arts registration", songs=co_missing))
    co_check = [h.title for h in health if h.statuses["copyright"] == CHECK]
    if co_check:
        acts.append(Action("co-confirm", "copyright", "Confirm these songs in the Copyright Office live records", [
            PLACES["copyright"].how_to_search,
            "A matching title alone may be someone else's song: look for your name as author or claimant.",
        ], LINKS["co_live"], PLACES["copyright"].search_label, songs=co_check))
    return acts


def record_actions(checks: list[CrossCheck]) -> list[Action]:
    """One action per place where records don't agree (PRD R33). They don't count toward Royalty Reach."""
    acts = []
    titles = {"songview": ("pro", "Fix the PRO records that don't agree"),
              "mlc": ("mlc", "Fix the MLC records that don't agree"),
              "copyright": ("copyright", "Check the Copyright Office records that don't agree")}
    for source, (place, title) in titles.items():
        found = [(c.title, f) for c in checks for f in c.by_place(source)]
        if not found:
            continue
        songs = list(dict.fromkeys(t for t, _ in found))
        steps = [f"{t}: {f.message}" for t, f in found][:8]
        steps += [FIX[source][0], DISAGREE_NOTE + " " + LINKS["wla"]]
        acts.append(Action(f"records-{source}", place, title, steps, FIX[source][1], FIX[source][2],
                           songs=songs, deadline=place == "mlc", reach=False))
    return acts


def build_health(reports: list[SongReport], answers: list[SongAnswers], profile: Profile,
                 checks: list[CrossCheck] | None = None) -> HealthReport:
    health = [song_health(r, a, profile) for r, a in zip(reports, answers)]
    data_through = next((r.data_through for r in reports if r.data_through), "")
    actions = build_actions(reports, answers, profile, health)
    extra = record_actions(checks or [])
    if extra:   # put each next to the other actions for its place, keeping the plan's order
        order = {k: i for i, k in enumerate(["mlc", "soundexchange", "pro", "home", "copyright"])}
        actions = sorted(actions + extra, key=lambda a: order[a.place])
    return HealthReport(songs=health, actions=actions, data_through=data_through)


# --- The checklist file the artist keeps (nothing is stored on our side) ---

def to_checklist(songs: list[dict], profile: Profile, answers: list[SongAnswers], done: set[str],
                 today: date | None = None) -> str:
    return json.dumps({
        "format": CHECKLIST_FORMAT, "version": CHECKLIST_VERSION,
        "saved": (today or date.today()).isoformat(),
        "songs": [{k: s.get(k, "") for k in ("title", "writers", "year", "country")} for s in songs],
        "profile": asdict(profile),
        "answers": [asdict(a) for a in answers],
        "done": sorted(done),
    }, indent=2, ensure_ascii=False)


def from_checklist(text: str) -> tuple[list[dict], Profile, list[SongAnswers], set[str]]:
    """Read a checklist file back. Raises ValueError with a plain message if it isn't one."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError) as e:
        raise ValueError(f"That file isn't a {APP_NAME} checklist.") from e
    if not isinstance(data, dict) or data.get("format") != CHECKLIST_FORMAT:
        raise ValueError(f"That file isn't a {APP_NAME} checklist.")
    if data.get("version") != CHECKLIST_VERSION:
        raise ValueError(f"That checklist was saved by a different version of {APP_NAME}.")
    songs = []
    for s in (data.get("songs") or [])[:MAX_SONGS]:
        if isinstance(s, dict) and str(s.get("title", "")).strip():
            year = s.get("year")
            songs.append({"title": str(s["title"])[:200], "writers": str(s.get("writers", ""))[:300],
                          "year": int(year) if str(year).isdigit() else "",
                          "country": str(s.get("country", ""))[:60]})
    raw_answers = data.get("answers") or []
    answers = []
    for i in range(len(songs)):
        a = raw_answers[i] if i < len(raw_answers) and isinstance(raw_answers[i], dict) else {}
        answers.append(SongAnswers(
            mlc=a.get("mlc") if a.get("mlc") in ANSWERS else UNSURE,
            pro=a.get("pro") if a.get("pro") in ANSWERS else UNSURE,
            home=a.get("home") if a.get("home") in ANSWERS else UNSURE,
            **{k: str(a.get(k) or "")[:600] for k in SongAnswers.TEXT_FIELDS}))
    profile = Profile.from_dict(data.get("profile") or {})
    done = {str(x)[:40] for x in (data.get("done") or []) if isinstance(x, str)}
    return songs, profile, answers, done


__all__ = ["MoneyGap", "money_at_stake", "record_actions", "Reach", "royalty_reach", "stream_split", "dollar_range", "dollar_range_text", "MONEY_NOTE",
           "PAY_PER_MILLION_STREAMS", "PAY_RATE_SOURCE", "PAY_RATE_LABEL",
           "RECORDING_PAY_PER_MILLION_STREAMS", "RECORDING_RATE_SOURCE", "RECORDING_RATE_LABEL", "MLC_HISTORICAL_UNPAID",
           "MLC_HISTORICAL_SOURCE", "action_gain", "STREAM_CHOICES", "MONEY_PLACES", "Profile", "SongAnswers", "SongHealth", "Action", "HealthReport", "build_health", "to_checklist",
           "from_checklist", "STATUS_LABEL", "STATUS_SYMBOL", "MLC_MARKET_SHARE_START", "YES", "NO", "UNSURE",
           "OK", "GAP", "CHECK", "NA", "OPTIONAL"]
