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
| `scripts/build_index.py` | Builds a unified `index.html` hub in your jobs folder across Triage runs, applications and interview prep pages |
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

## Using the result page

Each Triage run ends with `shortlist.html` in its result folder. It is one local file with no network calls, so it opens offline and keeps working when the postings are gone.

- **Filter:** the buttons pick a verdict (All, Apply, Maybe, To rank, Skip, and so on). Apply-Pending and Seen (Skip) appear only when there are rows for them. The Commute buttons filter by Near, Train or Far. The counter shows how many rows the filters leave.
- **Search:** type in the search box, or press `/` anywhere on the shortlist to jump to it. `Esc` clears the search. The search covers role, company, reason, location and the posting text.
- **Sort:** click a column heading, or focus it and press Enter or Space. The arrow shows the current sort. The default order is verdict first, then score.
- **Details:** click a row, or focus it and press Enter or Space, to expand it. The details show the assessment, strengths, gaps, the question for the recruiter, the listing facts, the office and train reach, and the full posting text as plain text.
- **Pick:** tick the rows you want to build resumes for, then use "Copy picked for Build". The copied line names each job with its ID, ready to paste into the chat.
- **Track:** the detail buttons copy a line such as "Track: applied to ..." to paste in the chat, and the status shows on the row. With `--applications`, the Applications tab lists every tracked application, with the next steps and the follow-ups that are due.
- **Card view:** the Card view button switches the table to cards: one per posting, with the verdict, score, role, company, commute and reason, and the same expandable details. Press it again for the table.
- **Saved view:** the verdict, commute filter, search, sort and view are remembered in this browser. Reset view clears them and goes back to the default.
- **Theme:** the Dark / Light button switches the colours and is remembered in this browser. The page follows your system setting until you choose.
- **Narrow screens and printing:** on a phone, Location and Years asked are hidden to fit the table, and the table scrolls sideways. Printing shows the table in black and white with the expanded rows, without the controls.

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

## Markets

Market rules live in `SKILL.md` section 7. `israel` covers personal data that stays off a CV, the military-service section, Hebrew versions and offer-stage items.

The legal notes are general information, not legal advice.
