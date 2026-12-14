"""The app's public name and the words visitors see about it.

Only the display name lives here. The repo, the rights_coach package, the app's web address and the
checklist file format keep their original names, so saved checklists and shared links keep working.
To rename the app again, change APP_NAME.
"""

APP_NAME = "Razz Matazz"
TAGLINE = "A free check for independent musicians."  # the banner image carries the slogan
DISCLAIMER = "Guidance only, not legal advice."

# The four places, in the colors the app uses for them.
PLACE_CARDS = [
    ("The MLC", "US streaming and download royalties for songwriters", "#7B2FF7", "#F1E8FF"),
    ("SoundExchange", "US digital radio royalties for performers and recording owners", "#F26B1D", "#FFEEDF"),
    ("Your PRO", "Performance royalties: radio, TV, live venues and streaming", "#1C7ED6", "#E3F0FC"),
    ("Copyright Office", "Pays nothing, but keeps the official record that you own your songs", "#0CA678", "#E0F6EE"),
]

HOWTO_WHY = (
    "In the US, music money is collected in **four places**, and each one pays you only if you've registered "
    "there. If you haven't, your royalties can sit unclaimed, and some may never reach you. From **April 2027**, "
    "the MLC may share out unclaimed US streaming royalties by market share instead of paying the songwriter."
)
HOWTO_WHAT = (
    f"{APP_NAME} checks the Copyright Office for you, opens each royalty search with your song already filled "
    "in, then gives you a step-by-step plan, a report and a checklist. It never collects money, registers songs "
    "for you or charges a fee: every registration happens on the official site, in your own account."
)
HOWTO_STEPS = [
    ("Your songs", "Tick what applies to you, add your artist name, then type or upload your songs."),
    ("Copyright check", "We search the Copyright Office records for you. Open each song to see what we found."),
    ("Royalty checks", "Click each Search button. The official site opens with your song filled in. "
                       "Answer Yes, No or Not sure."),
    ("Your plan", "See each song's status and your actions, most urgent first. Tick them off as you go."),
    ("Report and save", "Download your report to print or share, and your checklist to continue later."),
]
HOWTO_TIPS = [
    "Put your name first in Writers (\"Your Name; Co-writer\"): the searches use the first writer.",
    "Use the name on your registrations, which may differ from your stage name.",
    "\"Not sure\" is a fine answer. Your plan shows you how to find out.",
    "SoundExchange's search can't open pre-filled, so copy your artist name from us and paste it in.",
]
