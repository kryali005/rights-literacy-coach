# Rights Literacy Coach

A free, open-source learning tool for independent musicians in the US. Upload your song list, and it checks public US Copyright Office records for each song, then explains in plain language what was found and what to do next.

**Guidance only, not legal advice.** Non-commercial pilot.

## Why this exists

Royalties go unclaimed when a song isn't registered or isn't linked to its recordings. The Mechanical Licensing Collective (MLC) begins market-share distributions of unclaimed US mechanical royalties in April 2027, so independent songwriters who fix their registrations before then have the most to gain. Many don't know the difference between a song and a recording, or who collects what. This tool teaches that using their own catalog.

## What it does

For each song it returns one of five results:

| Result | Meaning |
| --- | --- |
| `registered` | A song (musical work) registration matches the exact title and a writer's name, or 2+ filings of that title were made within 2 years (co-publishers) |
| `possible_match` | A registration shares the title (or a spelling variant of it) but nothing ties it to the writers: the artist must confirm |
| `renewal_found` | Released before 1978; renewal records found, not the original registration |
| `public_domain` | Published in or before the current US public-domain cutoff year |
| `not_found` | No song registration with this title |

The AI coach then explains each result, cites an official source, and gives one next step (Copyright Office, MLC, PRO, SoundExchange).

## How it's built

```
Song list ──> checker (rules, no AI) ──> rights health report ──> AI coach (Claude) ──> plain-language plan
                   │                                                  │
          Copyright Office data                         cited notes in knowledge/
          (DuckDB, public domain)                       guardrails: approved sources only,
                                                        no legal advice, no money promises
```

- **Facts come from code, not the model.** `rights_coach/checker.py` decides the status with testable rules. Claude only explains it.
- **Grounded explanations.** The coach may cite only the URLs in `knowledge/`. A guardrail checks every answer and falls back to standard text if it fails.
- **Three ways to use it:** a web app (`app/`), an MCP server for Claude Desktop or any MCP client (`mcp_server/`), and Python (`rights_coach.service`).

### Why tuning, not fine-tuning

This project tunes the system rather than training a model:

- **Prompts are versioned** in `prompts/` and selected in `config.yaml`.
- **Matching settings** (title similarity, writer weight, thresholds) live in `config.yaml` and are tuned with `evals/tune.py` against a gold test set.
- **Every change is measured** with `evals/run_evals.py`, and CI blocks a change that lowers accuracy.

Fine-tuning doesn't fit here: there is little labeled data, the facts (registrations, public-domain dates) change every year, and a tuned model can't cite its sources. Retrieval plus evals keeps every answer traceable.

## Quick start (Windows PowerShell)

```powershell
git clone https://github.com/<your-account>/rights-literacy-coach
cd rights-literacy-coach
py -m venv .venv
.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process RemoteSigned
pip install -r requirements.txt
pytest                               # 28 tests
python evals\run_evals.py            # accuracy on the 20 gold songs
streamlit run app\streamlit_app.py   # the web app, in demo mode
```

Demo mode uses a small sample of registrations verified by hand in the Copyright Office's public records (`tests/fixtures/sample_records.csv`). To use the full data:

1. Download the Musical Works and Sound Recordings tabular files from the [Copyright Office datasets page](https://copyright.gov/economic-research/usco-datasets/) into `data\raw\`.
2. `python scripts\load_usco.py --inspect data\raw\<file>.csv` to check the columns.
3. `python scripts\load_usco.py data\raw\*.csv` to build `data\records.duckdb`.
4. `python evals\run_evals.py --data full` to measure accuracy on real data.

AI explanations: set your key with `setx ANTHROPIC_API_KEY "your-key"` and reopen PowerShell. Without a key, the app uses standard text.

## Use it from Claude Desktop (MCP)

Add this to Claude Desktop's config (Settings, Developer, Edit Config), with your own path:

```json
{
  "mcpServers": {
    "rights-literacy-coach": {
      "command": "C:\\path\\to\\rights-literacy-coach\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\rights-literacy-coach\\mcp_server\\server.py"]
    }
  }
}
```

Then ask Claude, "Is my song 'Purple Rain' by Prince registered?". Tools: `check_song`, `check_catalog`, `public_domain_status`, `explain_topic`. All are read-only.

To host it for others: `python mcp_server\server.py --http --host 0.0.0.0 --port 8000` serves MCP at `/mcp`. Put it behind HTTPS on a host such as Render or Fly.io before sharing the URL.

## Evals

| Command | What it checks |
| --- | --- |
| `pytest` | Every gold song's status, near-miss titles, guardrails, public-domain cutoff |
| `python evals\run_evals.py` | Lookup accuracy by category; writes `evals/results/latest.md` |
| `python evals\run_evals.py --judge` | Also scores AI explanations (faithfulness, uncertainty, clarity, actionability, safety) with an AI judge |
| `python evals\tune.py` | Grid-searches the matching settings |

**Current status:** 23/23 on the gold set with the sample data, and 39 automated tests. That set is too small: every tuning combination ties at 100%, so it can't yet tell good settings from bad. The next milestone is a 100-song gold set from real independent artists, measured on the full dataset.

## Limits

- US registrations only, from 1978 onward. Older records are in the Copyright Office's historical files.
- Matching is by title and names in the record. Many records name a publisher, not the writer, so a single registration with no writer named returns `possible_match` rather than `registered`.
- Titles in any script (for example Hindi in Devanagari) are transliterated to Latin letters before matching. Common spelling variants (ee/i, aa/a, sh/s, z/j, doubled letters) are flagged as `possible_match`, never `registered`.
- Add an optional `country` column (country of first release). Songs first released outside the US get advice that US registration is optional for them.
- Registration status is not ownership. Contracts, splits and disputes need a lawyer.
- The MLC, PROs and SoundExchange are not searched; the tool links to them instead.

## Project docs

- [PRIVACY.md](PRIVACY.md): what data is used and kept
- [DATA_SOURCES.md](DATA_SOURCES.md): sources and licenses
- [MODEL_CARD.md](MODEL_CARD.md): how the AI is used, risks and evals

## License

Code: MIT. Knowledge notes in `knowledge/`: CC BY 4.0. Copyright Office data: US government work.

## The royalty health check

Music money for an independent artist in the US is collected in four places, and each pays only if the artist is registered there. The app walks through all four in five steps:

1. **Your songs:** type them or upload a CSV; say whether you wrote them, perform on them and own the recordings.
2. **Copyright check (automatic):** searches the Copyright Office music records. This protects songs but pays nothing.
3. **Royalty checks (guided):** for the MLC, SoundExchange and your PRO, a button opens the organization's free public search and the artist answers Yes / No / Not sure.
4. **Your plan:** one action per gap, most urgent first (MLC actions carry the April 2027 market share deadline), each with the official link. Tick actions off as you go.
5. **Report and save:** a printable Royalty Health Report, and a checklist file the artist keeps and loads later to pick up where they left off. Nothing is stored on our side.

Workshop hosts can try it with made-up sample songs and download a one-page handout. The logic lives in `rights_coach/places.py` (the four places and their official links), `rights_coach/health.py` (statuses and the action plan) and `rights_coach/report.py` (the report and handout). Rights Check never collects money, charges a fee or files anything on an artist's behalf.

## Hosting the pilot (free)

The project computer only holds code. The data scripts refuse to run anywhere except GitHub Actions, so the music data is never stored on a personal laptop, and the app runs on Streamlit Community Cloud, not locally.

1. **Data (built in the cloud, never on your laptop):** run the `build-data` workflow from the Actions tab. It downloads the Copyright Office's music files on GitHub's servers, builds a slim music-only `records.duckdb` with `scripts/load_usco.py`, and uploads it to a public Hugging Face dataset with `scripts/publish_snapshot.py`. It needs a repo secret `HF_TOKEN` (a Hugging Face write token) and a repo variable `HF_DATASET` (e.g. `kryali005/rights-literacy-records`). The download link it prints looks like `https://huggingface.co/datasets/<user>/<name>/resolve/main/records.duckdb`.
2. **App:** on Streamlit Community Cloud, create an app from this repo, branch `master`, main file `app/streamlit_app.py`, Python 3.12.
3. **Secrets** (in the app's settings, never in the repo):
   - `RECORDS_URL = "<the download link>"`: the app downloads the data once at startup. Without it, the app runs in demo mode on the 35-record sample.
   - `ANTHROPIC_API_KEY = "<a key with a monthly spend limit>"`: optional. Without it, explanations use standard text.
   - `AI_EXPLANATIONS = "off"`: optional pause switch. Turns AI explanations off without deleting the key.
   - AI rate limits live in `config.yaml` under `ai:` (per visitor, per hour, per day, songs per call). When a limit
     is reached the app shows standard text instead. The Console spend limit is the hard cap behind them.

### How current the data is

The bulk dataset is a snapshot: the January 2026 release covers registrations through June 27, 2025, and the Office updates it rarely. Every unclear result (`not_found`, `possible_match`) says how far the data reaches and links to the Copyright Office's live public records, where the artist can confirm anything newer. When the Office publishes a new release, run `build-data` again with the new release name, then reboot the Streamlit app.
