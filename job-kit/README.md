# job-kit

An agent skill for job applications (works with Antigravity, Claude Code, and other `SKILL.md`-compatible agents). One package, five options:

- **Triage:** give it a job-search link (LinkedIn), search parameters, saved searches from your config, or a few postings and it reads them, ranks each against your master resume, level and location, and writes a shortlist ranked by match (High / Medium / Low). It then offers to run Build on the ones you pick. Browsing is read-only.
- **Build:** a resume tailored to a job posting, from your master resume, in your own design, fitted to your page limit.
- **Review:** a 100-point score (ATS readability, 6-second scan, XYZ impact, keyword match, writing, accuracy) and, for a full review, a panel of six reviewers run as subagents: ATS parser, technical recruiter, local-market recruiter, hiring manager, domain expert and fact checker. Every finding gets a decision in the report, and a script checks that none was left out.
- **Recruit:** a short cover letter and a private tailoring note with keywords, gaps, interview stories, likely questions and an offer-stage checklist.

- **Track:** a record of each application (what was sent, to whom, when, with which resume, status and next step), kept in your jobs folder, with an Applications tab on the result page and follow-ups that are due.

Every claim is checked against your master resume. The skill never invents numbers and keeps shipped, designed and in-progress work apart.

## Layout

| Path | What it is |
|---|---|
| `SKILL.md` | The skill |
| `config.example.md` | Template for your personal config |
| `scripts/crawl_postings.py` | Fetches every posting of a LinkedIn search, from a link, parameters or saved searches in the config (logged-out public pages, paced, resumable) |
| `scripts/build_results_page.py` | Builds the jobs.html result page (and the Applications tab) |
| `scripts/build_index.py` | Builds the `index.html` Job Dashboard in your jobs folder across Triage runs, applications and interview prep pages. The dashboard is always built (Triage and Track runs refresh it) and is the one page shown to the user; the other pages sit behind it |
| `scripts/serve_dashboard.py` | Optional local-only (`127.0.0.1`) server for the Job Dashboard: enables one-click direct saving for Dismiss/Restore and application status updates, and shuts itself down ~15s after the browser tab closes |
| `scripts/import_linkedin.py` | Imports a LinkedIn data export (.zip/folder) for ATS discovery, Profile Audit against your Master, and 1st-degree `connections.json` indexing |
| `scripts/import_whatsapp.py` | Imports job postings from a WhatsApp group chat export (.zip/.txt) into `postings.jsonl` with date and chatter filtering |
| `scripts/fetch_telegram.py` | Fetches job postings from public Telegram channels (`t.me/s/<channel>`) over IPv4 into `postings.jsonl` |
| `scripts/track.py` | Application tracker: add and update applications, follow-ups due, a copy of each resume sent |
| `scripts/office_distance.py` | Office location and walking distance to the nearest train station, with OpenStreetMap |
| `scripts/rail_stations.py` | Maintenance: adds station coordinates to `data/israel-rail.md` (generic, committed) |
| `scripts/verify_companies.py` | Maintenance: verifies live ATS endpoints in `data/israel-companies.json` and reports dead/zero-Israel boards |
| `scripts/update_skill.py` | Maintenance: checks for and applies `job-kit` updates (git fast-forward for clones, or tarball update + `VERSION` stamp for URL/standalone installs) |
| `scripts/rail_reach.py` | One-time setup: cities reachable from home by a direct train, from `data/israel-rail.md` |
| `data/israel-rail.md` | Generic Israel Railways stations and lines (no personal data) |
| `data/title-aliases.json`, `data/israel-cities.json` | Job-title wordings and Israeli city spellings the careers filter treats as the same; files of the same names in the jobs folder add to them |
| `data/israel-companies.json` | Generic catalog of Israeli tech company office addresses, public hybrid notes, and live-verified ATS endpoints |
| `LICENSE` | MIT License |
| `scripts/migrate_match_names.py` | One-time migration: renames the match values of older results to High / Medium / Low, with a backup |
| `scripts/recheck_open.py` | Checks whether shortlisted postings are still open and hides the closed ones; runs alone, or after a search with `--recheck` |
| `scripts/fetch_careers.py` | Fetches open positions from company careers pages (Greenhouse, Lever, Ashby, SmartRecruiters, Comeet, Workday, Oracle Recruiting Cloud, Phenom) in the same posting format |
| `scripts/postings_io.py` | Saves and reads postings: one JSON line per job in `postings.jsonl` (older one-Markdown-file-per-job folders are still read); also a command for adding a posting read in the browser or pasted |
| `scripts/triage_prefilter.py` | De-duplicates and pre-sorts saved postings against your config and master (with Delta Triage and optional `company_policies.json` cache) |
| `reviewers/` | One file per resume reviewer (who they are, what they get, what they must answer) and the shared answer format |
| `scripts/check_review.py` | Checks that a review report has a decision for every reviewer finding and a row for every experience bullet |
| `scripts/render_and_check.py` | Renders a resume/cover letter HTML to PDF via headless Edge/Chrome and checks page limit, placeholders and banned phrases |
| `templates/` | Four one-page ATS-friendly resume templates (`resume-modern.html` default, `resume-classic.html`, `resume-compact.html`, `resume-editorial.html`) with placeholder content |
| `tests/` | Leak checks, data sanity checks and script tests (`python tests/run_tests.py`) |

## Setup

1. Install the skill: copy or link this folder into your agent's skills directory (for example `~/.gemini/antigravity/skills/job-kit/` or `~/.claude/skills/job-kit/`).
2. Open your agent in the folder for your job search and ask for what you want, for example "which of these jobs fit me?". On first use it asks for your current resume, home city and target roles, and writes `job-kit.config.md` there for you. To fill it in by hand instead, copy `config.example.md`.
3. Keep a master resume: every fact you might use, in Markdown. Optional private notes go below the marker line set in the config.
4. Optional: fill `domains:` in `job-kit.config.md` (`headline`, `lead_with`, `gaps`, `cut_first`) and pick one of the built-in templates in `templates/` (`resume-modern.html`, `resume-classic.html`, `resume-compact.html`, `resume-editorial.html`) or keep your own custom template in `<jobs folder>/templates/`.

Then ask, for example: "Build a resume for this posting", "Review my resume", or "Prepare the application for Company X", paste a LinkedIn search link and ask "which of these should I apply to?", or say "find senior C++ jobs in Israel from the last week" / "run my searches".

## Requirements

- Python 3 (standard library only) for the Triage scripts. Automated access to LinkedIn is against its terms: use the fetcher only for your own job search, at its default pace.

- poppler-utils (`pdfinfo`, `pdftotext`, `pdffonts`, `pdftoppm`) for checks.
- A headless Chromium (Playwright, Chrome or Edge) to render HTML to PDF.

## Tests

Run everything with one command from this folder:

```
python tests/run_tests.py
```

- **Leaks:** no personal data in the skill folder, the git repository or `job-kit.zip` (emails, phone numbers, LinkedIn profiles, home paths, and every identity value in your own config), no personal result files there, and `.gitignore` covers every file the skill writes for you.
- **Data:** station and line data, `config.example.md` against the keys the scripts read, the docs against the scripts, and, when found, your own config and Triage results (`prefilter.json`, `verdicts.json`, `addresses.json`, `jobs.html` with no network loads, posting files).
- **Scripts:** each script on fake fixtures and local mock servers; nothing goes to the network.

It finds `job-kit.config.md`, `job-kit.zip` and `<jobs folder>/Triage` next to this folder; point elsewhere with `--config`, `--zip` and `--results`, or run only the generic checks with `--no-personal`. Your config is read at run time and its values are never printed in full. Warnings are listed at the end and do not fail the run.

## Architecture

Color legend: **Blue** = Deterministic Python script · **Purple** = AI Agent · **Green** = Human decision · **Amber** = Data store

### 1. End-to-End Pipeline

```mermaid
flowchart TD
  classDef py fill:#e8f2fc,stroke:#2f6feb,color:#1b1f24
  classDef ai fill:#f3e8ff,stroke:#8250df,color:#1b1f24
  classDef human fill:#e6f6ec,stroke:#1a7f37,color:#1b1f24
  classDef store fill:#fff8e1,stroke:#9a6700,color:#1b1f24

  subgraph S0["0. SETUP (once)"]
    direction LR
    S01["0.1 Config"]:::ai
    S02["0.2 rail_reach.py"]:::py
    S03["0.3 rail_stations.py"]:::py
    S04["0.4 import_linkedin.py"]:::py
  end

  subgraph S1["1. INTAKE"]
    direction LR
    S11["1.1 crawl_postings.py"]:::py
    S12["1.2 fetch_careers.py"]:::py
    S13["1.3 Browser Intake"]:::ai
    S14["1.4 Pasted Text or Link"]:::ai
    S15["1.5 import_whatsapp.py"]:::py
    S16["1.6 fetch_telegram.py"]:::py
  end

  POSTS[("postings.jsonl")]:::store

  subgraph S2["2. TRIAGE"]
    direction LR
    S21["2.1 triage_prefilter.py"]:::py
    S22["2.2 Ranking by match"]:::ai
    S23["2.3 office_distance.py"]:::py
    S24["2.4 Triage Report"]:::ai
    S21 --> S22 --> S23
    S22 --> S24
  end

  subgraph S3["3. RESULTS"]
    direction LR
    S31["3.1 build_results_page.py"]:::py
    S32["3.2 build_index.py<br/>Job Dashboard"]:::py
    S33["3.3 serve_dashboard.py<br/>(optional)"]:::py
    S31 --> S32 --> S33
  end

  PICK{"You pick, dismiss<br/>or ask the recruiter"}:::human

  subgraph S4["4. APPLY"]
    direction LR
    S41["4.1 Build Resume"]:::ai
    S42["4.2 render_and_check.py"]:::py
    S43["4.3 Review (6-Agent Panel)"]:::ai
    S44["4.4 Recruit (Letter + Prep)"]:::ai
    S41 --> S42 --> S43 --> S44
  end

  subgraph S5["5. TRACK"]
    direction LR
    S51["5.1 track.py add / update"]:::py
    S52["5.2 track.py due"]:::py
    S53["5.3 applications.html"]:::py
    S51 --> S52
    S51 --> S53
  end

  S0 --> S1 --> POSTS --> S2 --> S3 --> PICK --> S4 --> S5
  S5 -- "rebuilds the dashboard" --> S3
```

### 2. Data in a Triage run

```mermaid
flowchart TD
  classDef py fill:#e8f2fc,stroke:#2f6feb,color:#1b1f24
  classDef ai fill:#f3e8ff,stroke:#8250df,color:#1b1f24
  classDef store fill:#fff8e1,stroke:#9a6700,color:#1b1f24

  CAT[("data/israel-companies.json<br/>public catalog, read-only")]:::store
  POL[("company_policies.json, companies.json<br/>jobs folder, private")]:::store
  LP["load_policies: catalog + overrides"]:::py
  INT["1.1 crawl_postings.py<br/>1.2 fetch_careers.py"]:::py
  OTH["1.3 to 1.6<br/>browser, pasted, WhatsApp, Telegram"]:::py
  POSTS[("postings.jsonl")]:::store
  CFG[("job-kit.config.md + Master")]:::store
  OLD[("earlier runs: verdicts.json<br/>dismissed.json, applications.json")]:::store
  S21["2.1 triage_prefilter.py"]:::py
  PRE[("prefilter.json")]:::store
  S22["2.2 Ranking (AI)"]:::ai
  S23["2.3 office_distance.py"]:::py
  VER[("verdicts.json")]:::store

  CAT --> LP
  POL -- "overrides" --> LP
  LP -- "companies, ATS ids" --> INT
  LP -- "work mode" --> S21
  LP -- "office address" --> S23
  INT --> POSTS
  OTH --> POSTS
  POSTS --> S21
  CFG --> S21
  OLD -- "seen-low, in-progress" --> S21
  S21 --> PRE
  PRE --> S22
  S22 -- "verdict, reason, notes" --> VER
  VER -- "High and Medium rows" --> S23
  S23 -- "adds office" --> VER
```

Ranking also reads the config and master, and saves a company address or work mode it learned to `company_policies.json` for later runs.

### 3. Data behind the dashboard

```mermaid
flowchart TD
  classDef py fill:#e8f2fc,stroke:#2f6feb,color:#1b1f24
  classDef ai fill:#f3e8ff,stroke:#8250df,color:#1b1f24
  classDef store fill:#fff8e1,stroke:#9a6700,color:#1b1f24

  RUN[("postings.jsonl, prefilter.json<br/>verdicts.json")]:::store
  CON[("connections.json")]:::store
  DIS[("dismissed.json")]:::store
  APP[("applications.json")]:::store
  S04["0.4 import_linkedin.py"]:::py
  S31["3.1 build_results_page.py"]:::py
  S32["3.2 build_index.py"]:::py
  S33["3.3 serve_dashboard.py"]:::py
  S41["4.1 Build Resume"]:::ai
  S51["5.1 track.py"]:::py

  S04 --> CON
  RUN --> S31
  CON -- "contacts per company" --> S31
  DIS -- "hidden rows" --> S31
  APP -- "status badge, Applications tab" --> S31
  S31 --> S32 --> S33
  S33 -- "Dismiss / Restore" --> DIS
  S33 -- "status buttons" --> S51
  S41 -- "ready" --> S51
  S51 --> APP
```

The company catalog ships with the skill and no run writes to it; only the maintenance script `verify_companies.py` rewrites it, and only with `--out`. What a run learns about a company goes to the jobs folder, whose entries override the catalog's.

## Data files

Everything below lives in the jobs folder. The scripts write these files; the agent writes only `verdicts.json`, `addresses.json` and `company_policies.json`. A field marked `?` is optional.

| File | Written by | Record |
|---|---|---|
| `Triage/<run>/postings/postings.jsonl` | every intake script, `postings_io.py add` | One JSON object per line: `id`, `title`, `company`, `location`, `mode`, `posted`, `link`, `source`, `body` |
| `Triage/<run>/prefilter.json` | `triage_prefilter.py` | `read`, `duplicates_dropped`, `reposts_merged`, `candidate_years`, `rows` (below) |
| `Triage/<run>/verdicts.json` | the agent, then `office_distance.py` | By job id: `verdict` (`High`, `Medium`, `Low`), `check_days?` (a High row whose office days are not confirmed), `reason`, `strengths?`, `gaps?`, `question?`, `notes?`, `score?` (0 to 10, replaces the computed score), `office?` |
| `Triage/<run>/addresses.json` | the agent | Job id to street address |
| `Triage/dismissed.json` | `serve_dashboard.py`, `recheck_open.py` | By job id: `date`, `title`, `company`, `reason` |
| `Triage/_all/` | `build_index.py` | All runs merged, newest first. Generated: do not edit |
| `Applications/applications.json` | `track.py` | `version`, `applications` (below). The previous version is kept as `.bak` |
| `company_policies.json`, `companies.json` | the agent or you | By company name: `ats?`, `address?`, `default_mode?`, `cities?` (by city: `mode?`, `address?`). Both override the shipped catalog; `companies.json` wins over `company_policies.json` |
| `connections.json` | `import_linkedin.py` | `total`, `by_company` (lists of `name`, `role`, `company`, `url`, `priority`) |

**A `rows` entry in `prefilter.json`:**

- From the posting: `id`, `title`, `company`, `location`, `mode`, `posted`, `link`, `source`, `file`
- Read by the script: `years`, `level`, `location_check`, `commute`, `required` and `matched` (counts), `requirements`, `nice_to_have`, `stack`, `gaps`
- Outcome: `status`, `reasons`, `hints`. `status` is `review`, `low-hint`, `unread`, `in-progress` or `seen-low` (ranked Low in an earlier run, or dismissed)

**An `applications` entry in `applications.json`:**

- `id`, `company`, `role`, `job_id`, `link`, `channel`, `contact`, `created`, `applied` (date sent)
- `status`: `outreach`, `ready`, `applied`, `screening`, `interview`, `offer`, or closed: `accepted`, `rejected`, `withdrawn`, `no-response`
- `next`: `date` and `action`, or null
- `events`: `date`, `type` (`status`, `file`, `note` or `follow-up`), `note`, and `status` on a status event
- `resume?` and `cover_letter?`: `path`, `sent_copy`, `sha256` (first 16 characters), `date`
- `triage?`: `folder`, `verdict`, `reason`, `page`

## Markets

Market rules live in `SKILL.md` section 7. `israel` covers personal data that stays off a CV, the military-service section, Hebrew versions and offer-stage items.

The legal notes are general information, not legal advice.
