#!/usr/bin/env python3
"""Fetch open positions from company careers pages that run on a public applicant-tracking API,
and save each one in the posting format triage_prefilter.py reads (the same as crawl_postings.py).
Standard library only.

    python fetch_careers.py --config job-kit.config.md --out DIR             # every company in the config
    python fetch_careers.py --config job-kit.config.md --company drivenets --out DIR
    python fetch_careers.py --detect "https://company.com/careers"         # which system a careers page uses

Supported systems (public, documented job-board APIs, no sign-in):
  greenhouse       boards-api.greenhouse.io/v1/boards/<id>/jobs
  lever            api.lever.co/v0/postings/<id>
  ashby            api.ashbyhq.com/posting-api/job-board/<id>
  smartrecruiters  api.smartrecruiters.com/v1/companies/<id>/postings
  comeet           www.comeet.co/careers-api/2.0/company/<id>/positions?token=<token>

Config block (in job-kit.config.md):

  companies:
    - name: DriveNets
      ats: comeet
      id: <company uid>
      token: <public token from the careers page>
      keywords: software, embedded, network      # optional: keep titles containing any of these
    - name: Example
      ats: greenhouse
      id: example

Positions are kept when their location mentions Israel or one of the cities in the config (city,
nearby_cities, train_cities), and, if keywords are set (per company, or `careers_keywords` for
all), when the title contains one of them. Job IDs are prefixed by system ("gh-123") so they never
clash with LinkedIn IDs. Rerunning skips IDs already saved.
"""
import argparse, glob, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

UA = "job-kit-triage/1.0 (personal job search)"
PREFIX = {"greenhouse": "gh", "lever": "lv", "ashby": "ab", "smartrecruiters": "sr", "comeet": "cm"}


def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace")
    time.sleep(1.0)
    return body


def text_of(fragment):
    s = html.unescape(fragment or "")
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</ul>|</h\d>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "\n- ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def mode_of(*vals):
    v = " ".join(str(x) for x in vals if x).lower()
    for k, out in (("hybrid", "Hybrid"), ("remote", "Remote"), ("on-site", "Onsite"), ("onsite", "Onsite"), ("on site", "Onsite")):
        if k in v:
            return out
    return ""


# --- one function per system: each returns a list of dicts with id, title, location, mode, posted, link, description

def greenhouse(c):
    d = json.loads(get(f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(c['id'])}/jobs?content=true"))
    return [{"id": str(j["id"]), "title": j.get("title", ""), "location": (j.get("location") or {}).get("name", ""),
             "mode": mode_of((j.get("location") or {}).get("name")), "posted": (j.get("updated_at") or "")[:10],
             "link": j.get("absolute_url", ""), "description": text_of(j.get("content"))} for j in d.get("jobs", [])]


def lever(c):
    d = json.loads(get(f"https://api.lever.co/v0/postings/{urllib.parse.quote(c['id'])}?mode=json"))
    out = []
    for j in d:
        cat = j.get("categories") or {}
        parts = [j.get("descriptionPlain") or text_of(j.get("description"))]
        for l in j.get("lists") or []:
            parts.append(l.get("text", "") + "\n" + text_of(l.get("content")))
        parts.append(j.get("additionalPlain") or text_of(j.get("additional")))
        posted = time.strftime("%Y-%m-%d", time.gmtime(j["createdAt"] / 1000)) if j.get("createdAt") else ""
        out.append({"id": j["id"], "title": j.get("text", ""), "location": cat.get("location", ""),
                    "mode": mode_of(j.get("workplaceType"), cat.get("location")), "posted": posted,
                    "link": j.get("hostedUrl", ""), "description": "\n\n".join(p for p in parts if p)})
    return out


def ashby(c):
    d = json.loads(get(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(c['id'])}"))
    return [{"id": j["id"], "title": j.get("title", ""), "location": j.get("location", ""),
             "mode": mode_of(j.get("workplaceType"), "remote" if j.get("isRemote") else ""), "posted": (j.get("publishedAt") or "")[:10],
             "link": j.get("jobUrl", ""), "description": j.get("descriptionPlain") or text_of(j.get("descriptionHtml"))}
            for j in d.get("jobs", []) if j.get("isListed", True)]


def smartrecruiters(c, keep):
    base = f"https://api.smartrecruiters.com/v1/companies/{urllib.parse.quote(c['id'])}/postings"
    out, offset = [], 0
    while True:
        d = json.loads(get(f"{base}?limit=100&offset={offset}"))
        for j in d.get("content", []):
            loc = j.get("location") or {}
            where = ", ".join(x for x in (loc.get("city"), loc.get("country")) if x)
            item = {"id": j["id"], "title": j.get("name", ""), "location": where,
                    "mode": "Remote" if loc.get("remote") else mode_of(loc.get("hybrid") and "hybrid"),
                    "posted": (j.get("releasedDate") or "")[:10],
                    "link": f"https://jobs.smartrecruiters.com/{c['id']}/{j['id']}", "description": ""}
            if keep(item):  # details cost one request each: fetch only the ones kept
                det = json.loads(get(f"{base}/{j['id']}"))
                secs = ((det.get("jobAd") or {}).get("sections") or {})
                item["description"] = "\n\n".join(text_of((secs.get(k) or {}).get("text")) for k in
                                                  ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
                item["link"] = det.get("postingUrl") or item["link"]
                out.append(item)
        offset += 100
        if offset >= d.get("totalFound", 0):
            return out


def comeet(c):
    if not c.get("token"):
        sys.exit(f"{c['name']}: comeet needs `token` (the public token on the company's careers page)")
    d = json.loads(get(f"https://www.comeet.co/careers-api/2.0/company/{urllib.parse.quote(c['id'])}/positions?"
                       + urllib.parse.urlencode({"token": c["token"], "details": "true"})))
    out = []
    for j in d:
        loc = j.get("location") or {}
        where = loc.get("name") or ", ".join(x for x in (loc.get("city"), loc.get("country")) if x)
        desc = "\n\n".join(f"{x.get('name', '')}\n{text_of(x.get('value'))}" for x in (j.get("details") or []))
        out.append({"id": j.get("uid", ""), "title": j.get("name", ""), "location": where,
                    "mode": mode_of(j.get("workplace_type")), "posted": (j.get("time_updated") or "")[:10],
                    "link": j.get("url_comeet_hosted_page") or j.get("url_active_page") or "", "description": desc})
    return out


SYSTEMS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "comeet": comeet}

# --- config and saving

def load_companies(path):
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    out, cur, inside = [], None, False
    for raw in lines:
        line = re.sub(r"\s+#.*$", "", raw).rstrip()
        if not line.strip():
            continue
        if not raw.startswith((" ", "\t", "-")):
            inside = line.strip().lower() == "companies:"
            continue
        m = re.match(r"^\s*(-\s*)?([A-Za-z_]+):\s*(.*)$", line) if inside else None
        if not m:
            continue
        if m.group(1):
            cur = {}
            out.append(cur)
        if cur is not None:
            cur[m.group(2).lower()] = m.group(3).strip().strip("\"'")
    return out


def config_value(path, key):
    m = re.search(rf"^{key}:\s*(.*)$", open(path, encoding="utf-8", errors="replace").read(), re.M)
    if not m:
        return []
    v = re.sub(r"\s+#.*$", "", m.group(1)).strip()
    if v.startswith("[") and v.endswith("]"):
        return [x.strip().strip("\"'") for x in v[1:-1].split(",") if x.strip()]
    return [v.strip("\"'")] if v else []


def safe(s, n=40):
    return re.sub(r"[^\w .,&+-]", "", s or "x").strip()[:n] or "x"


def save(out, company, system, j):
    jid = f"{PREFIX[system]}-{j['id']}"
    text = (f"# {j['title']}\n\nCompany: {company}\nLocation: {j['location']}\nWork mode: {j['mode']}\n"
            f"Posted: {j['posted']}\nLink: {j['link']}\nJob ID: {jid}\nSource: {system} careers page\n\n{j['description']}\n")
    with open(os.path.join(out, f"{safe(company)} - {jid}.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return jid


def detect(url):
    page = get(url)
    found = []
    for system, pat in (("greenhouse", r"boards(?:-api)?\.greenhouse\.io/(?:v1/boards/|embed/job_board\?for=)?([\w-]+)"),
                        ("lever", r"jobs\.lever\.co/([\w.-]+)"), ("ashby", r"jobs\.ashbyhq\.com/([\w.-]+)"),
                        ("smartrecruiters", r"(?:jobs|careers)\.smartrecruiters\.com/([\w.-]+)"),
                        ("comeet", r"comeet\.(?:co|com)/(?:jobs|careers-api/2\.0/company)/(?:[\w.-]+/)?([0-9A-F]{2}\.[0-9A-F]{3})")):
        for m in re.finditer(pat, page, re.I):
            found.append((system, m.group(1)))
    token = re.search(r"token[\"']?\s*[:=]\s*[\"']([0-9A-F]{16,})[\"']", page, re.I)
    if not found:
        print("no supported system found on that page; read it in the browser pane instead (SKILL.md, Intake)")
        return
    for system, cid in dict.fromkeys(found):
        print(f"  - name: <company>\n    ats: {system}\n    id: {cid}" + (f"\n    token: {token.group(1)}" if system == "comeet" and token else ""))


def refuse_inside_skill(path):
    skill = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    p = os.path.realpath(path)
    if (p == skill or p.startswith(skill + os.sep)) and not p.startswith(os.path.join(skill, "private") + os.sep):
        sys.exit(f"refusing to write inside the skill folder ({p})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--company", help="name(s) from the companies block, comma-separated; default all")
    ap.add_argument("--out")
    ap.add_argument("--detect", help="a careers page URL: print the config entry for it")
    a = ap.parse_args()
    if a.detect:
        return detect(a.detect)
    if not (a.config and a.out):
        sys.exit("give --config and --out (or --detect URL)")
    refuse_inside_skill(a.out)
    os.makedirs(a.out, exist_ok=True)
    comps = load_companies(a.config)
    if a.company:
        want = {x.strip().lower() for x in a.company.split(",")}
        comps = [c for c in comps if c.get("name", "").lower() in want]
    if not comps:
        sys.exit("no companies to fetch: add a `companies:` block to the config (see this script's header)")
    places = ["israel", "ישראל"] + [p.lower() for k in ("city", "nearby_cities", "train_cities") for p in config_value(a.config, k)]
    gkw = [k.lower() for k in config_value(a.config, "careers_keywords")]
    total = 0
    for c in comps:
        system = (c.get("ats") or "").lower()
        if system not in PREFIX or not c.get("id"):
            print(f"[{c.get('name')}] skipped: ats must be one of {', '.join(PREFIX)} and id is required")
            continue
        kw = [k.strip().lower() for k in c.get("keywords", "").split(",") if k.strip()] or gkw

        def keep(j):
            loc = (j["location"] or "").lower()
            in_place = not loc or any(p and p in loc for p in places) or j["mode"] == "Remote" and "israel" in loc
            return in_place and (not kw or any(k in j["title"].lower() for k in kw))

        try:
            jobs = smartrecruiters(c, keep) if system == "smartrecruiters" else [j for j in SYSTEMS[system](c) if keep(j)]
        except (OSError, ValueError, KeyError) as e:
            print(f"[{c['name']}] failed: {e}")
            continue
        new = 0
        for j in jobs:
            jid = f"{PREFIX[system]}-{j['id']}"
            if glob.glob(os.path.join(a.out, f"* - {glob.escape(jid)}.md")):
                continue
            if len(re.findall(r"\w+", j["description"])) < 12:
                j["description"] += "\n\n(description incomplete: read it at the link)"
            save(a.out, c["name"], system, j)
            new += 1
        total += new
        print(f"[{c['name']}] {system}: kept {len(jobs)}, new {new}")
    print(f"total new postings: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
