# job-kit config

Copy this file to your jobs folder as `job-kit.config.md` and fill it in. It holds your personal details, so keep it out of any public repository.

name: Alex Example
city: City
phone: 050-000-0000            # used exactly as written
email: name@example.com
linkedin: linkedin.com/in/example
github:                        # leave empty if not active

jobs_folder: /path/to/Jobs
master: Resume - Master.md     # source of truth, relative to jobs_folder
private_marker: "Private Working Notes"   # content below this line is private
general_resume: Resume - Name.pdf
template: templates/resume-modern.html   # built-in: resume-modern.html (default) | resume-classic.html | resume-compact.html | resume-editorial.html, or a custom copy in <jobs folder>/templates/
market: israel                 # israel | default
page_limit: 1
documents_language: English

domains:                       # optional per-domain tailoring hints (headline, lead_with, gaps, cut_first)
  systems-cpp:
    headline: "Senior C++ Engineer | Systems & Concurrency | Linux"
    lead_with: "<top matching master items>"
    gaps: "<honest gaps & framing>"
    cut_first: "<least relevant bullets>"

# Triage (job-search shortlisting)
max_commute: 60 min            # or an area, e.g. "Haifa area"
work_mode: [onsite, hybrid]    # onsite | hybrid | remote
target_titles: [Senior Software Engineer]
seniority: Senior              # level(s) you are aiming for, e.g. Senior, Staff; Triage flags titles above them
years_experience:              # optional; read from the master when empty
dealbreakers: []               # e.g. ["relocation", "on-call 24/7", "clearance required"]
triage_limit:                  # optional cap on listings read per search; empty = all
nearby_cities: []              # cities within the commute; your city always counts
max_office_days: 3             # most office days a week you accept on a hybrid role
train_cities: []               # cities a direct train reaches in acceptable time, e.g. [Tel Aviv, Herzliya]
max_office_days_train: 2       # most office days a week you accept in a train city
careers_keywords: []           # optional override; when empty, derived from target_titles + extra_keywords
extra_keywords: []             # optional niche terms (e.g. [kernel, linux, asic]) added to derived careers keywords
companies:                     # 1-line catalog name (`- Cisco`) or full custom block (`fetch_careers.py --detect <URL>`)
  - name: Example Ltd
    ats: greenhouse            # greenhouse | lever | ashby | smartrecruiters | comeet | workday | oracle | phenom
    id: example                # board id from the careers page URL (workday: host like example.wd5; oracle: host)
    # token: <comeet: public token; workday: careers site name; oracle: site number such as CX_1001>
    # facet: <workday: key=id|id for Israel; oracle: Israel location id>   (optional)
searches:                      # saved job searches, run with "run my searches"
  - name: senior-swe
    keywords: Senior Software Engineer
    location: Israel           # or geoid: <LinkedIn geoId>
    jobage: 7                  # days: 1, 7, 14 or 30
    worktype: hybrid           # onsite | remote | hybrid (optional)
telegram:                      # public Telegram job channel usernames (optional, fetch_telegram.py)
  - hitech_jobs_in_israel      # Israel Hi-Tech jobs (Hebrew & English, active)
  - hitechjobsisrael           # Israel software engineering jobs (active)
  - israjobs                   # HighTech Israel Jobs (English & Russian, active)

current_title_line: "Current Title, Group (Previous Title until <date>)"

banned_phrases:
  - "from design to production"
  - "owns end to end"

design_notes: |
  Describe your design rules here (fonts, colours, header graphic) so the skill keeps them.

personal_rules: |
  Any extra rules, for example: tailoring stays subtle; no sentence aimed at a specific company.
