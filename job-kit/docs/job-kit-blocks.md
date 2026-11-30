# job-kit: תתי-בלוקים וקלט/פלט

## א. הבלוקים הגדולים ותתי-הבלוקים

```
0. SETUP (once)                1. INTAKE                      2. TRIAGE
 0.1 config                     1.1 LinkedIn crawler            2.1 pre-filter (+ Delta & cache)
 0.2 train cities               1.2 careers-page fetcher        2.2 ranking (Claude + Apply-Pending)
 0.3 station coordinates        1.3 browser intake              2.3 office distance (+ policy cache)
 0.4 LinkedIn export import     1.4 pasted text / file          2.4 report

3. RESULTS                     4. APPLY                       5. TRACK
 3.1 results page               4.1 Build (resume)              5.1 add / update
     (+ Score, Pick, ?embed=1)  4.2 Render & verify             5.2 due / list / scan
 3.2 unified hub (index.html)   4.3 Review (score + panel)      5.3 applications page
     (+ All Runs combined)      4.4 Recruit (letter + prep)

 All blocks read: job-kit.config.md, Master resume, company_policies.json, profiles/, market rules
```

```
 0 --> 1 --> [postings/] --> 2 --> 3 --> (you pick) --> 4 --> 5
                              ^  |                            |
                              |  +-> [company_policies.json]  |
                              +----- "in progress" / "seen" --+
```

---

## ב. כל תת-בלוק: מה נכנס, מה קורה, מה יוצא

### 0. SETUP

```
0.1 config                         (Claude, once)
 IN : master resume, your answers
 DO : fill config.example.md, ask once for what is missing
 OUT: job-kit.config.md  (city, nearby_cities, work_mode, target_titles,
                          searches:, companies:, ...)

0.2 train cities                   rail_reach.py --home <city> --exclude <nearby>
 IN : city, data/israel-rail.md (stations + lines)
 DO : list cities on a direct line from home, Claude proposes <=75 min, you approve
 OUT: train_cities + max_office_days_train in the config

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

### 1. INTAKE  (all four write the same posting record)

```
 posting record = postings/postings.jsonl  (or <Company> - <id>.md)
   id, title, company, location, mode, posted, link, source, body
```

```
1.1 LinkedIn crawler               crawl_postings.py
 IN : --url <search URL>  |  --keywords --location --jobage --worktype --distance
      |  --config + --search all|<name>
 DO : logged-out public pages, 3s + jitter per request, page until results end,
      fetch each full description, skip closed, stop on bot-check / rate limit
 OUT: postings/postings.jsonl  (Job ID = LinkedIn id, clean link)
      crawl-state*.json  (resume point for a rerun)
      console: how many saved, where it stopped

1.2 careers-page fetcher           fetch_careers.py
 IN : --detect <careers URL>      -> prints a companies: entry (or "not supported")
      --config (companies: block) [--company X] --out postings/
 DO : call the public ATS API (Greenhouse, Lever, Ashby, SmartRecruiters,
      Comeet, Workday, Oracle Recruiting Cloud), keep jobs in Israel / your cities
      (+ title keywords if set), skip IDs already saved
 OUT: postings/postings.jsonl  with prefixed ID: gh- lv- ab- sr- cm- wd- or-
      console: "[Company] system: kept N, new M"
 NOT: Eightfold, own sites  -> use 1.3

1.3 browser intake                 (Claude in the browser pane, read-only)
 IN : a search URL or careers page (AllJobs, Drushim, Eightfold, ...)
 DO : scroll / page to the end, open each job for the full text,
      never click Apply / Save, stop on CAPTCHA or sign-in
 OUT: postings/postings.jsonl via postings_io.py add (ID prefixed by board)

1.4 pasted text / file             (Claude)
 IN : text, file, or a single job link
 OUT: postings/postings.jsonl via postings_io.py add
```

### 2. TRIAGE

```
2.1 pre-filter                     triage_prefilter.py   (when > ~15 postings)
 IN : postings/, config, master resume, jobs folder
      (company folders, Applications/applications.json,
       prior Triage/*/verdicts.json, optional company_policies.json)
 DO : drop duplicate IDs and reposts, clean links, read years asked
      (requirements first, skip company-history boilerplate),
      level vs you, city -> tier (near / train / far) + office days
      (with company_policies.json fallback when mode is blank),
      required terms vs master, AI-aimed instructions, unread text,
      already tracked / company folder exists, Delta Triage (prior Skip -> seen-skip)
 OUT: prefilter.json + prefilter.md
      row status: review | skip-hint | unread | in-progress | seen-skip
      shortlist.html (first version, no verdicts)

2.2 ranking                        (Claude)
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
 DO : geocode office (OSM, cached per company/city), nearest heavy-rail station, walking route
 OUT: "office" entry added to each row in verdicts.json
      (address, station, distance, minutes)

2.4 report                         (Claude)
 IN : verdicts, prefilter
 OUT: Triage/Triage - <search> - <date>.md
      summary line, table Apply -> Maybe -> Skip, notes per Apply/Maybe,
      unread + in progress, "what the search says"
```

### 3. RESULTS

```
3.1 results page                   build_results_page.py
 IN : prefilter.json, verdicts.json, postings/ (full text),
      Applications/applications.json (optional)
 DO : one self-contained HTML, 0-10 weighted Score, filter / sort, Pick checkboxes,
      ?embed=1 mode for hub embedding, click row -> assessment + posting text
 OUT: shortlist.html  (+ Applications tab, status on tracked rows)

3.2 unified hub                    build_index.py
 IN : Triage/*/, Applications/, config, master, LinkedIn Audit
 DO : merge all runs into Triage/_all/shortlist.html (deduped),
      single-tab SPA with Run switcher, inline Report (.md) & Docs viewer
 OUT: <jobs folder>/index.html
```

### 4. APPLY  (only for jobs you pick)

```
4.1 Build                          (Claude)
 IN : posting, master, profile, template, closest earlier tailored resume,
      triage gap map
 DO : map terms -> master evidence, plan, write, fit one page
 OUT: <Company>/Resume - <Name> - <Company>.html / .md
      <Company>/<Company> - Job Posting.md
      track.py add --status ready

4.2 Render & verify                render_and_check.py
 IN : HTML resume/letter, job-kit.config.md
 DO : headless Edge/Chrome PDF render, check page limit, placeholders ([N]/TODO),
      banned phrases (built-in + config), optional poppler checks
 OUT: <Company>/Resume - <Name> - <Company>.pdf  (+ optional PNG)

4.3 Review                         (Claude + 6 reviewer subagents for a full review)
 IN : resume PDF, posting, master, profile, market rules
 DO : pdftotext / pdfinfo / page image, score A-F (100), panel:
      ATS, recruiter 10s, local recruiter, hiring manager, domain engineer, fact checker
 OUT: Resume Review - <name> - <date>.md  (score, critical issues, tiered fixes)

4.4 Recruit                        (Claude)
 IN : posting, tailored resume, master, panel output
 OUT: <Company>/Cover Letter - <Name> - <Company>.html / .pdf
      <Company>/Tailoring Note - <Company>.md
      (keywords, gaps, interview stories, likely questions, offer checklist)
```

### 5. TRACK

```
5.1 add / update                   track.py add | update <ref>
 IN : what you tell Claude ("sent to X via LinkedIn"), --triage <run> --job-id,
      --status --date --channel --contact --resume --next --action
 DO : set status + default next step, copy the sent resume to
      <Company>/Sent/<date> - <file> with SHA-256, keep .bak
 OUT: Applications/applications.json, applications.html rebuilt

5.2 due / list / scan              track.py due | list | scan
 IN : applications.json, company folders
 OUT: console: follow-ups due, active list, built resumes not tracked yet

5.3 applications page              track.py page / build_results_page.py --applications
 OUT: Applications/applications.html  (also the tab inside shortlist.html)

 feedback: tracked job IDs -> 2.1 marks them "in-progress", not ranked again
           prior Skip verdicts -> 2.1 marks them "seen-skip" (Delta Triage)
```
