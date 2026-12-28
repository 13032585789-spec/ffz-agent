# FFZ search agent

A daily agent and website for finding **Fossil Free Zone (FFZ) candidates**, built for
[LINGO – Leave it in the Ground Initiative](https://leave-it-in-the-ground.org). It runs on free
infrastructure only: GitHub Actions, GitHub Pages and GitHub Models.

Every day it:

1. reads its settings and judging rules from a Google Sheet (Config and Rules tabs);
2. plans new web searches across the active search categories, in each region's languages;
3. reads the most promising pages and records each new place with the LINGO Zone Checklist
   (Q1 extraction … Q7 backup), one **Evidence** row per answer with source, excerpt and evidence level;
4. fills in evidence for a few existing candidates and flags conflicts and possible exclusions;
5. logs the run and publishes the website.

The agent never confirms a zone, changes a status or contacts anyone. People do that, in the sheet or
through the verification page.

## How it decides

| Evidence level | Meaning | Strongest answer it can support |
|---|---|---|
| A Official | government document, regulator data, operator's formal report | No |
| B Media | state media, major outlet, industry press reporting facts | No |
| C Claim | promotion, claim without figures | Partly |
| D AI inference | the model's own reasoning | ? |

These caps, and the China check on electricity (grid power is mostly coal; green certificates do not
count), are enforced in `ffz_agent/rules.py` after the model answers, so the model cannot override them.
Each new candidate also gets a "Category" evidence row that states what the answers alone support.

## Parts

| Path | What it is |
|---|---|
| `ffz_agent/` | the agent (Python) |
| `site/` | the website (static HTML, reads `site/data/*.json`): overview, map, candidates with evidence, run log, method |
| `ffz_agent/geo.py` | map coordinates: `Lat`/`Lng` columns in the sheet if filled, else OpenStreetMap lookup (cached in `site/data/geocache.json`), else the province capital, shown as approximate |
| `apps_script/` | optional verification page for colleagues (Google Apps Script, runs inside the sheet) |
| `templates/ffz-sheet-template.xlsx` | empty sheet with the tabs, dropdowns, Config and Rules |
| `.github/workflows/daily.yml` | daily search, then publish |
| `.github/workflows/site.yml` | every 4 hours: copy manual changes from the sheet to the website |
| `tests/` | offline tests with a fake model and fake web |

## Set up (about 20 minutes)

### 1. The sheet
Use the existing team sheet, or upload `templates/ffz-sheet-template.xlsx` to Google Drive and open it
as a Google Sheet. Copy its id from the URL (`/spreadsheets/d/<id>/edit`).

### 2. A Google service account (free)
1. Open <https://console.cloud.google.com>, create a project (e.g. `ffz-agent`).
2. Enable the **Google Sheets API** for the project.
3. IAM & Admin → Service accounts → Create. No roles are needed.
4. Open the account → Keys → Add key → JSON. A key file downloads. Keep it private.
5. Share the sheet with the service account's email (`…@….iam.gserviceaccount.com`) as **Editor**.

### 3. The repository
1. Create the repository from this code (public, so GitHub Pages is free).
2. Settings → Secrets and variables → Actions:
   - Secret `GOOGLE_SERVICE_ACCOUNT_JSON`: paste the whole key file.
   - Variable `SHEET_ID`: the sheet id.
   - Optional variables: `LLM_MODEL` (default `openai/gpt-4.1-mini`), `MAX_MODEL_CALLS` (default 40),
     `PAGES_PER_RUN` (default 10).
3. Settings → Pages → Source: **GitHub Actions**.
4. Actions → "Daily FFZ search" → **Run workflow** once to test. The run summary lists what it did.

### 4. Optional: the verification page
1. In the sheet: Extensions → Apps Script. Paste `apps_script/Code.gs`, add an HTML file named
   `Verify` with `apps_script/Verify.html`. Save.
2. Deploy → New deployment → Web app. Execute as: **User accessing the web app**. Who has access:
   **Anyone within your organisation**. Copy the web app URL.
3. Put the URL in `site/config.js` (`verifyUrl`). Each candidate on the website then has a
   "Verify or update" button. Only people who can edit the sheet can save.

## Running another country
Copy the repository and the sheet. In the Config tab set Regions and a `Languages: <region>` row, and
rewrite the search categories' example queries. The Rules tab and `rules.py` hold the China electricity
check; it only applies to rows whose region is China.

## Costs and limits
Everything above is free. GitHub Models' free tier is rate limited, so a run makes at most
`MAX_MODEL_CALLS` model calls (about 20–30 on a normal day). Web search uses the `ddgs` package
(no API key); some search backends may block a run now and then, which shows in the run summary.
To use a paid model instead, set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` to any
OpenAI-compatible endpoint.

## Local test
```
pip install -r requirements-dev.txt
python -m pytest -q
```

## Data and privacy
The website shows what is in the sheet: places and public sources. Do not put personal contact
details in the sheet's public columns; keep them in a separate, private file.
