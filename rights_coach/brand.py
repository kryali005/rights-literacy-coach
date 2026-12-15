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
