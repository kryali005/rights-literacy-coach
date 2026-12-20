"""The app's public name and the words visitors see about it.

Only the display name lives here. The repo, the rights_coach package, the app's web address and the
checklist file format keep their original names, so saved checklists and shared links keep working.
To rename the app again, change APP_NAME.
"""

APP_NAME = "JiyaCues"
TAGLINE = "A free check for independent musicians."  # the banner carries "Get your music money home." and "Don't let your royalties go to someone else."
MADE_BY = "Built by music people, enriched by AI."  # shown right after TAGLINE under the banner
DISCLAIMER = "Guidance only, not legal advice."

# Palette: College Navy #002244, Action Green #69BE28, Wolf Gray #A5ACAF.
NAVY, GREEN, GRAY = "#002244", "#69BE28", "#A5ACAF"

# The four places: name, one line, accent color, card background.
PLACE_CARDS = [
    ("The MLC", "Streaming and download royalties for songwriters", NAVY, "#E6ECF2"),
    ("SoundExchange", "Digital radio royalties for performers and recording owners", GREEN, "#EEF8E6"),
    ("Your PRO", "Performance royalties: radio, TV, venues, streaming", GRAY, "#F1F2F3"),
    ("Copyright Office", "No pay, but the official record that you own your songs", NAVY, "#E6ECF2"),
]

REACH_NOTE = ("Royalty Reach counts the places each song is set up to be paid. "
              "It's not a dollar amount or a promise of payment.")

HOWTO_WHY = (
    "US music money is collected in **four places**. Each pays only if you're registered. From **April 2027**, "
    "the MLC may share out unclaimed streaming royalties instead of paying the songwriter."
)
HOWTO_WHAT = (
    f"{APP_NAME} checks the Copyright Office for you, sets up the other searches, and gives you a plan, a report "
    "and a checklist. It never collects money, registers for you or charges a fee."
)
HOWTO_STEPS = [
    ("Your songs", "Tell us about you and add your songs."),
    ("Copyright check", "We search the Copyright Office for you."),
    ("Royalty checks", "Click each Search button, look, then answer."),
    ("Your plan", "Your to-do list, most urgent first."),
    ("Report and save", "Download your report and checklist."),
]
HOWTO_TIPS = [
    "List your name first in Writers.",
    "Use the name on your registrations, not only your stage name.",
    "\"Not sure\" is fine. Your plan shows how to find out.",
]

# ---------- About and Terms (shown in the footer of every page and on the About and Terms page) ----------
CONTACT_EMAIL = "rightscheck.pilot@gmail.com"
FOOTER = (f"{APP_NAME} is a free educational tool, guidance only and not legal advice. It isn't affiliated "
          "with or endorsed by the MLC, ASCAP, BMI, SESAC, GMR, SoundExchange or the US Copyright Office. "
          "Records may be incomplete or out of date: always confirm with the official source.")
NOT_AFFILIATED = ("JiyaCues isn't affiliated with or endorsed by the MLC, ASCAP, BMI, SESAC, GMR, SoundExchange "
                  "or the US Copyright Office. Their names are used only to point you to official sources.")


def terms_sections(data_through: str = "") -> list[tuple[str, str]]:
    """The About and Terms page: (heading, text) pairs. data_through is the Copyright Office snapshot date."""
    through = f" Our copy of Copyright Office records covers registrations through {data_through}." if data_through else ""
    return [
        ("Educational purpose", f"{APP_NAME} is a free educational tool. It doesn't collect royalties, register "
                                "songs or act on your behalf. Guidance only, not legal advice."),
        ("No relationship", f"Using {APP_NAME} doesn't create a lawyer-client, agent or manager relationship."),
        ("Not affiliated", NOT_AFFILIATED.replace("JiyaCues", APP_NAME)),
        ("Data accuracy", "Records come from public sources and may be incomplete or out of date. Always confirm "
                          "with the official source." + through),
        ("AI explanations", "Some explanations are written by AI and can contain mistakes. The facts come from "
                            "official records and the app's own rules, never from AI."),
        ("Royalty amounts", "Dollar ranges are rough guidance from published averages, not actuals and not a "
                            "promise of payment. Verify them with each royalty registration source."),
        ("No warranty or liability", "Provided as is, without warranties of any kind. We aren't liable for "
                                     "decisions made using this tool."),
        ("Privacy", f"{APP_NAME} stores nothing you enter: your songs, answers and anything you copy in stay in "
                    "this browser tab and are gone when you close it, unless you download your own checklist "
                    "file. If AI explanations are turned on, song titles, writer names, years and the check "
                    "results are sent to Anthropic's API to write them. The feedback form is separate and keeps "
                    f"only what you choose to send. Questions or removal requests: {CONTACT_EMAIL}."),
        ("Age", f"For users 18 and over, or 13 to 17 with a parent's or guardian's permission. {APP_NAME} is not "
                "for children under 13."),
    ]


# Help for artists with big catalogs: a prompt they paste into their own AI assistant to turn a distributor
# export or a song list into the upload template. The app never sees what they paste there.
BULK_LIST_PROMPT = """Turn the song list below into a CSV file with exactly these columns:
title,writers,year,country

Rules:
- One row per song (not per recording). If the same song appears more than once (remix, live, acoustic,
  radio edit), keep one row with the original title.
- writers: every songwriter's full name, separated by semicolons, e.g. Jane Doe; Sam Lee.
  Leave it blank if the list doesn't say. Don't guess names.
- year: the year the song was first released, 4 digits. Leave it blank if unknown. Don't guess.
- country: the country where the song was first released, e.g. US or India. Use US if not stated.
- Keep titles exactly as spelled in the list, in any language or script.
- Put a title or name that contains a comma in double quotes.
- Leave out everything else: shares, ISRCs, earnings, bank details, emails and addresses.
- Reply with the CSV only.

Song list:
[paste your distributor export, spreadsheet columns or typed list here]"""

BULK_LIST_TIPS = ("Have hundreds of songs? Most distributors (DistroKid, CD Baby, TuneCore and others) let you "
                  "export your catalog. Paste that export into an AI assistant you already use, with the prompt "
                  "below, and upload the CSV it gives you. Up to 200 songs per check. Before you paste, check the "
                  "assistant's data settings, and leave out contracts, earnings and bank details. Your "
                  "co-writers' names are their personal details too.")
