# job-kit

A Claude skill for job applications. One package, five options:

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
| `scripts/import_linkedin.py` | Imports a LinkedIn data export (.zip/folder) for ATS discovery and Profile Audit against your Master |
| `scripts/track.py` | Application tracker: add and update applications, follow-ups due, a copy of each resume sent |
| `scripts/office_distance.py` | Office location and walking distance to the nearest train station, with OpenStreetMap |
| `scripts/rail_stations.py` | Maintenance: adds station coordinates to `data/israel-rail.md` (generic, committed) |
| `scripts/rail_reach.py` | One-time setup: cities reachable from home by a direct train, from `data/israel-rail.md` |
| `data/israel-rail.md` | Generic Israel Railways stations and lines (no personal data) |
| `scripts/fetch_careers.py` | Fetches open positions from company careers pages (Greenhouse, Lever, Ashby, SmartRecruiters, Comeet, Workday, Oracle Recruiting Cloud) in the same posting format |
| `scripts/postings_io.py` | Saves and reads postings: one JSON line per job in `postings.jsonl` (older one-Markdown-file-per-job folders are still read); also a command for adding a posting read in the browser or pasted |
| `scripts/triage_prefilter.py` | De-duplicates and pre-sorts saved postings against your config and master (with Delta Triage and optional `company_policies.json` cache) |
| `scripts/render_and_check.py` | Renders a resume/cover letter HTML to PDF via headless Edge/Chrome and checks page limit, placeholders and banned phrases |
| `templates/resume-template.html` | One-page resume design with placeholder content |
| `profiles/` | Generic domain profiles (networking, embedded, systems C/C++, AI infrastructure) |
| `tests/` | Leak checks, data sanity checks and script tests (`python tests/run_tests.py`) |

## Setup

1. Install the skill: copy this folder into your skills directory (for Claude Code, `~/.claude/skills/job-kit/`), or upload it as a skill in Claude.
2. In your jobs folder, create `job-kit.config.md` from `config.example.md`.
3. Write a master resume: every fact you might use, in Markdown. Optional private notes go below the marker line set in the config.
4. Copy `profiles/` into your jobs folder and fill in "Lead with" and "Known gaps" for the fields you apply to.
5. Optional: copy `templates/resume-template.html` and adjust the design once.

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

## Markets

Market rules live in `SKILL.md` section 7. `israel` covers personal data that stays off a CV, the military-service section, Hebrew versions and offer-stage items.

The legal notes are general information, not legal advice.
