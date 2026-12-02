# job-kit

An agent skill for job applications (works with Antigravity, Claude Code, and other `SKILL.md`-compatible agents). One package, five options:

- **Triage:** give it a job-search link (LinkedIn), search parameters, saved searches from your config, or a few postings and it reads them, ranks each against your master resume, level and location, and writes an apply / maybe / skip shortlist. It then offers to run Build on the ones you pick. Browsing is read-only.
- **Build:** a resume tailored to a job posting, from your master resume, in your own design, fitted to your page limit.
- **Review:** a 100-point score (ATS readability, 6-second scan, XYZ impact, keyword match, writing, accuracy) and, for a full review, a panel of six reviewers run as subagents: ATS parser, technical recruiter, local-market recruiter, hiring manager, domain engineer and fact checker.
- **Recruit:** a short cover letter and a private tailoring note with keywords, gaps, interview stories, likely questions and an offer-stage checklist.

- **Track:** a record of each application (what was sent, to whom, when, with which resume, status and next step), kept in your jobs folder, with an Applications tab on the result page and follow-ups that are due.

Every claim is checked against your master resume. The skill never invents numbers and keeps shipped, designed and in-progress work apart.

## Layout

| Path | What it is |
|---|---|
| `SKILL.md` | The skill |
| `config.example.md` | Template for your personal config |
| `scripts/crawl_postings.py` | Fetches every posting of a LinkedIn search, from a link, parameters or saved searches in the config (logged-out public pages, paced, resumable) |
| `scripts/build_results_page.py` | Builds the shortlist.html result page (and the Applications tab) |
| `scripts/build_index.py` | Builds a unified `index.html` hub in your jobs folder across Triage runs |
| `scripts/import_linkedin.py` | Imports a LinkedIn data export (.zip/folder) for ATS discovery, Profile Audit against your Master, and 1st-degree `connections.json` indexing |
| `scripts/import_whatsapp.py` | Imports job postings from a WhatsApp group chat export (.zip/.txt) into `postings.jsonl` with date and chatter filtering |
| `scripts/fetch_telegram.py` | Fetches job postings from public Telegram channels (`t.me/s/<channel>`) over IPv4 into `postings.jsonl` |
| `scripts/track.py` | Application tracker: add and update applications, follow-ups due, a copy of each resume sent |
| `scripts/office_distance.py` | Office location and walking distance to the nearest train station, with OpenStreetMap |
| `scripts/rail_stations.py` | Maintenance: adds station coordinates to `data/israel-rail.md` (generic, committed) |
| `scripts/verify_companies.py` | Maintenance: verifies live ATS endpoints in `data/israel-companies.json` and reports dead/zero-Israel boards |
| `scripts/rail_reach.py` | One-time setup: cities reachable from home by a direct train, from `data/israel-rail.md` |
| `data/israel-rail.md` | Generic Israel Railways stations and lines (no personal data) |
| `data/israel-companies.json` | Generic catalog of Israeli tech company office addresses, public hybrid notes, and live-verified ATS endpoints |
| `LICENSE` | MIT License |
| `scripts/fetch_careers.py` | Fetches open positions from company careers pages (Greenhouse, Lever, Ashby, SmartRecruiters, Comeet, Workday, Oracle Recruiting Cloud, Phenom) in the same posting format |
| `scripts/postings_io.py` | Saves and reads postings: one JSON line per job in `postings.jsonl` (older one-Markdown-file-per-job folders are still read); also a command for adding a posting read in the browser or pasted |
| `scripts/triage_prefilter.py` | De-duplicates and pre-sorts saved postings against your config and master (with Delta Triage and optional `company_policies.json` cache) |
| `scripts/render_and_check.py` | Renders a resume/cover letter HTML to PDF via headless Edge/Chrome and checks page limit, placeholders and banned phrases |
| `templates/resume-template.html` | One-page resume design with placeholder content |
| `tests/` | Leak checks, data sanity checks and script tests (`python tests/run_tests.py`) |

## Setup

1. Install the skill: copy or link this folder into your agent's skills directory (for example `~/.gemini/antigravity/skills/job-kit/` or `~/.claude/skills/job-kit/`).
2. In your jobs folder, create `job-kit.config.md` from `config.example.md`.
3. Write a master resume: every fact you might use, in Markdown. Optional private notes go below the marker line set in the config.
4. Optional: fill `domains:` in `job-kit.config.md` (`headline`, `lead_with`, `gaps`, `cut_first`) and copy `templates/resume-template.html` to adjust the design once.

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
- **Data:** station and line data, `config.example.md` against the keys the scripts read, the docs against the scripts, and, when found, your own config and Triage results (`prefilter.json`, `verdicts.json`, `addresses.json`, `shortlist.html` with no network loads, posting files).
- **Scripts:** each script on fake fixtures and local mock servers; nothing goes to the network.

It finds `job-kit.config.md`, `job-kit.zip` and `<jobs folder>/Triage` next to this folder; point elsewhere with `--config`, `--zip` and `--results`, or run only the generic checks with `--no-personal`. Your config is read at run time and its values are never printed in full. Warnings are listed at the end and do not fail the run.

## Architecture

Color legend: **Blue** = Deterministic Python script · **Purple** = AI Agent · **Green** = Human decision · **Amber** = Data store

### 1. End-to-End Pipeline

```mermaid
flowchart LR
  classDef py fill:#e8f2fc,stroke:#2f6feb,color:#1b1f24
  classDef ai fill:#f3e8ff,stroke:#8250df,color:#1b1f24
  classDef human fill:#e6f6ec,stroke:#1a7f37,color:#1b1f24
  classDef store fill:#fff8e1,stroke:#9a6700,color:#1b1f24

  AUTO["Daily Automation 08:30"]:::ai --> S52["5.2 track.py due"]:::py
  AUTO --> S1["1. INTAKE"]

  subgraph S0["0. SETUP (once)"]
    S01["0.1 Config"]:::ai
    S02["0.2 rail_reach.py"]:::py
    S03["0.3 rail_stations.py"]:::py
    S04["0.4 import_linkedin.py"]:::py
  end

  subgraph S1["1. INTAKE"]
    S11["1.1 crawl_postings.py"]:::py
    S12["1.2 fetch_careers.py"]:::py
    S13["1.3 Browser Intake"]:::ai
    S14["1.4 Pasted Text or Link"]:::ai
    S15["1.5 import_whatsapp.py"]:::py
    S16["1.6 fetch_telegram.py"]:::py
  end

  POSTS[("postings.jsonl")]:::store

  subgraph S2["2. TRIAGE"]
    S21["2.1 triage_prefilter.py"]:::py
    S22["2.2 Ranking + Apply-Pending"]:::ai
    S23["2.3 office_distance.py"]:::py
    S24["2.4 Triage Report"]:::ai
    S21 --> S22 --> S23 --> S24
  end

  subgraph S3["3. RESULTS"]
    S31["3.1 build_results_page.py"]:::py
    S32["3.2 build_index.py"]:::py
    S31 --> S32
  end

  PICK{"You Pick Jobs"}:::human

  subgraph S4["4. APPLY"]
    S41["4.1 Build Resume"]:::ai
    S42["4.2 render_and_check.py"]:::py
    S43["4.3 Review (6-Agent Panel)"]:::ai
    S44["4.4 Recruit (Letter + Prep)"]:::ai
    S41 --> S42 --> S43 --> S44
  end

  subgraph S5["5. TRACK"]
    S51["5.1 track.py add / update"]:::py
    S53["5.3 applications.html"]:::py
    S51 --> S53
  end

  S0 --> S1 --> POSTS --> S2 --> S3 --> PICK --> S4 --> S5
```

### 2. Data Stores & Feedback Loops

```mermaid
flowchart TD
  classDef py fill:#e8f2fc,stroke:#2f6feb,color:#1b1f24
  classDef ai fill:#f3e8ff,stroke:#8250df,color:#1b1f24
  classDef store fill:#fff8e1,stroke:#9a6700,color:#1b1f24

  CFG[("job-kit.config.md + Master")]:::store
  POL[("company_policies.json")]:::store
  VER[("prior verdicts.json")]:::store
  APP[("applications.json")]:::store

  S21["2.1 triage_prefilter.py"]:::py
  S22["2.2 Ranking (AI)"]:::ai
  S23["2.3 office_distance.py"]:::py
  S31["3.1 build_results_page.py"]:::py
  S41["4.1 Build Resume"]:::ai
  S51["5.1 track.py"]:::py

  CFG --> S21
  CFG --> S22
  CFG --> S41

  S22 -- "new address / mode" --> POL
  POL -- "cached mode" --> S21
  POL -- "cached address" --> S23

  S22 -- "prior Skip -> seen-skip (Delta Triage)" --> VER
  VER --> S21

  S41 -- "ready" --> S51
  S51 -- "status + timeline" --> APP
  APP -- "tracked job -> in-progress" --> S21
  APP -- "status badge + Applications tab" --> S31
```

### Sub-blocks (Inputs / Processing / Outputs)

#### 0. SETUP

```text
0.1 config                         (AI, once)
 IN : master resume, your answers
 DO : fill config.example.md, ask once for what is missing
 OUT: job-kit.config.md  (city, nearby_cities, work_mode, target_titles,
                          searches:, companies:, ...)

0.2 train cities                   rail_reach.py --home <city> --exclude <nearby>
 IN : city, data/israel-rail.md (stations + lines)
 DO : list cities on a direct line from home, propose <=75 min, you approve
 OUT: train_cities + max_office_days_train in job-kit.config.md

0.3 station coordinates            rail_stations.py   (maintenance, generic)
 IN : data/israel-rail.md
 DO : OpenStreetMap lookup, 1 req/s
 OUT: "Station @lat,lon" lines in data/israel-rail.md

0.4 LinkedIn export import         import_linkedin.py
 IN : LinkedIn export (.zip or folder), config, master
 DO : probe public ATS boards for Company Follows.csv (--detect-ats),
      audit Profile/Positions/Skills/Education vs master
 OUT: LinkedIn Audit.md + suggested companies: YAML entries
```

#### 1. INTAKE

```text
1.1 LinkedIn crawler               crawl_postings.py
 IN : --url <search URL> | --keywords --location --jobage --worktype --distance
      | --config + --search all|<name>
 DO : logged-out public pages, 3s + jitter per request, page until results end,
      fetch each full description, skip closed, stop on bot-check / rate limit
 OUT: postings/postings.jsonl  (Job ID = LinkedIn id, clean link)
      crawl-state*.json  (resume point for a rerun)

1.2 careers-page fetcher           fetch_careers.py
 IN : --detect <careers URL> -> prints a companies: entry (or "not supported")
      --config (companies: block) [--company X] --out postings/
 DO : call public ATS API (Greenhouse, Lever, Ashby, SmartRecruiters,
      Comeet, Workday, Oracle Recruiting Cloud), keep jobs in Israel / cities
      (+ title keywords if set), skip IDs already saved
 OUT: postings/postings.jsonl  with prefixed ID: gh- lv- ab- sr- cm- wd- or-

1.3 browser intake                 (AI in browser pane, read-only)
 IN : search URL or careers page (AllJobs, Drushim, Eightfold, ...)
 DO : scroll / page to the end, open each job for full text,
      never click Apply / Save, stop on CAPTCHA or sign-in
 OUT: postings/postings.jsonl via postings_io.py add

1.4 pasted text / file             (AI)
 IN : text, file, or a single job link
 OUT: postings/postings.jsonl via postings_io.py add

1.5 WhatsApp chat export           import_whatsapp.py
 IN : --export <chat.zip or .txt> --out postings/ [--group X] [--days 14]
 DO : parse Android/iOS exports (Hebrew/English), filter by date & job signals,
      extract title, company, Israeli city, mode, clean link; skip duplicates
 OUT: postings/postings.jsonl  with prefixed ID: wa-

1.6 public Telegram channels       fetch_telegram.py
 IN : --channel X | --config (telegram: block) --out postings/ [--days 14]
 DO : fetch t.me/s/<channel> over IPv4, paginate backward via ?before=,
      filter non-job chatter, extract fields & clean link; skip duplicates
 OUT: postings/postings.jsonl  with prefixed ID: tg-
```

#### 2. TRIAGE

```text
2.1 pre-filter                     triage_prefilter.py
 IN : postings/, config, master, jobs folder
      (company folders, applications.json, prior verdicts.json, company_policies.json)
 DO : drop duplicate IDs and reposts, clean links, extract years asked
      (requirements first, skip company-history boilerplate),
      level vs candidate, city -> tier + office days (with policy cache fallback),
      required terms vs master, AI-injection check, Delta Triage (prior Skip -> seen-skip)
 OUT: prefilter.json + prefilter.md
      row status: review | skip-hint | unread | in-progress | seen-skip

2.2 ranking                        (AI)
 IN : prefilter.json (review + skip-hint rows), posting texts, master, config
 DO : fit (Strong / Weak / Gap per requirement), seniority, location + mode,
      auto-populate company_policies.json via web search when mode/address unknown
 OUT: verdicts.json
      { "<id>": { verdict: Apply|Apply-Pending|Maybe|Skip, reason,
                  strengths[], gaps[], question } }
      company_policies.json (updated with newly discovered address / mode)

2.3 office distance                office_distance.py   (Apply/Apply-Pending/Maybe in train cities)
 IN : prefilter.json, verdicts.json, addresses.json, company_policies.json,
      station coordinates from data/israel-rail.md
 DO : geocode office (OSM, cached per company/city), nearest rail station, walking route
 OUT: "office" entry added to each row in verdicts.json

2.4 report                         (AI)
 IN : verdicts.json, prefilter.json
 OUT: Triage/Triage - <search> - <date>.md
```

#### 3. RESULTS

```text
3.1 results page                   build_results_page.py
 IN : prefilter.json, verdicts.json, postings/, applications.json (optional)
 DO : self-contained HTML, 0-10 weighted Score, filter / sort, Pick checkboxes,
      one-click action buttons, ?embed=1 mode, click row -> summary + posting text
 OUT: shortlist.html  (+ Applications tab, status on tracked rows)

3.2 unified hub                    build_index.py
 IN : Triage/*/, Applications/, config, master, LinkedIn Audit
 DO : merge all runs into Triage/_all/shortlist.html (deduped),
      single-tab SPA with Run switcher, inline Report (.md) & Docs viewer
 OUT: <jobs folder>/index.html
```

#### 4. APPLY

```text
4.1 Build                          (AI)
 IN : posting, master, profile, template, closest tailored resume, triage gap map
 DO : map terms -> master evidence, plan, write, fit one page
 OUT: <Company>/Resume - <Name> - <Company>.html / .md
      <Company>/<Company> - Job Posting.md
      track.py add --status ready

4.2 Render & verify                render_and_check.py
 IN : HTML resume/letter, job-kit.config.md
 DO : headless Edge/Chrome PDF render, check page limit, placeholders ([N]/TODO),
      banned phrases (built-in + config), optional poppler checks
 OUT: <Company>/Resume - <Name> - <Company>.pdf  (+ optional PNG)

4.3 Review                         (AI + 6 reviewer subagents)
 IN : resume PDF, posting, master, profile, market rules
 DO : pdftotext / pdfinfo / page image, score A-F (100), panel:
      ATS, recruiter 10s, local recruiter, hiring manager, domain engineer, fact checker
 OUT: Resume Review - <name> - <date>.md

4.4 Recruit                        (AI)
 IN : posting, tailored resume, master, panel output
 OUT: <Company>/Cover Letter - <Name> - <Company>.html / .pdf
      <Company>/Tailoring Note - <Company>.md
```

#### 5. TRACK

```text
5.1 add / update                   track.py add | update <ref>
 IN : user update, --triage <run> --job-id, --status --date --channel --contact --resume
 DO : set status + default next step, copy sent resume to <Company>/Sent/ with SHA-256
 OUT: Applications/applications.json, applications.html rebuilt

5.2 due / list / scan              track.py due | list | scan
 IN : applications.json, company folders
 OUT: console: follow-ups due, active list, untracked built resumes

5.3 applications page              track.py page / build_results_page.py --applications
 OUT: Applications/applications.html  (and Applications tab inside shortlist.html)
```

## Markets

Market rules live in `SKILL.md` section 7. `israel` covers personal data that stays off a CV, the military-service section, Hebrew versions and offer-stage items.

The legal notes are general information, not legal advice.
