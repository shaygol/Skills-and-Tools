#!/usr/bin/env python3
"""Fetch open positions from company careers pages that run on a public applicant-tracking API,
and save each one through postings_io.py (the same as crawl_postings.py).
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
  workday          <id>.myworkdayjobs.com/wday/cxs/<tenant>/<site>/jobs   (id: nvidia.wd5, token: the site name)
  oracle           <id>/hcmRestApi/resources/latest/recruitingCEJobRequisitions   (id: host, token: site number)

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
    - name: Example Workday          # workday: `--detect <careers URL>` prints id, token and the Israel facet
      ats: workday
      id: example.wd5
      token: ExternalCareerSite
      facet: locations=<id>|<id>     # optional: limits the listing to Israel
    - name: Example Oracle           # oracle: token is data-sitenumber on the careers page
      ats: oracle
      id: careers.example.com
      token: CX_1001
      facet: <Israel location id>    # optional

Positions are kept when their location mentions Israel or one of the cities in the config (city,
nearby_cities, train_cities), and, if keywords are set (per company, or `careers_keywords` for
all), when the title contains one of them. Job IDs are prefixed by system ("gh-123") so they never
clash with LinkedIn IDs. Rerunning skips IDs already saved. Positions in the right place that only the title
filter dropped are counted, and listed in title-filtered.txt in the output folder (rewritten on every run).
Positions the location filter dropped are listed the same way in location-filtered.txt. Spelling variants
such as "Tel-Aviv", "Petach Tikva", "TLV", "ISR" and Hebrew names count as Israel, for every
Israeli city, not only the ones in the config.
"""
import argparse, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import postings_io
from _common import (curl_fallback, israel_city_spellings, load_policies, parse_config, place_key, refuse_inside_skill,
                     title_aliases)

UA = "job-kit-triage/1.0 (personal job search)"
PREFIX = {"greenhouse": "gh", "lever": "lv", "ashby": "ab", "smartrecruiters": "sr", "comeet": "cm", "workday": "wd", "oracle": "or", "phenom": "ph"}
DROPPED_NAME = "title-filtered.txt"  # not .md or .jsonl, so postings_io never reads it as a posting
BACKOFF = (4, 10, 16, 22)  # seconds to wait after a 429 / challenge page, one wait per retry


def _send(req, timeout):
    """One request, retried after a pause when the site answers 429 or 503 (Workday sits behind Cloudflare, which
    blocks some requests at random). A challenge page is never worked around: after the last retry it is an error."""
    for wait in (*BACKOFF, None):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode("utf-8", "replace")
            time.sleep(1.0)
            return body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or wait is None:
                if e.code == 429:
                    raise OSError("blocked by the site's bot protection (HTTP 429); run again later") from e
                raise
            time.sleep(wait)
        except (urllib.error.URLError, OSError):
            if req.full_url.startswith("https://"):
                fb = curl_fallback(req, timeout)
                if fb is not None:
                    time.sleep(1.0)
                    return fb
            raise


def get(url, timeout=30, accept="application/json"):
    return _send(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept}), timeout)


def post_json(url, body, timeout=30):
    return _send(urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
        "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json"}), timeout)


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


# --- location

LOCATION_DROPPED_NAME = "location-filtered.txt"


def with_israel(where, country):
    """The system's own country field decides: a location of an Israeli posting always says Israel."""
    if str(country or "").upper() in ("IL", "ISRAEL") and "israel" not in where.lower():
        return f"{where}, Israel".strip(", ")
    return where


def israeli_cities(jobs_folder=None):
    """For careers pages that name a city and no country: israel-cities.json and the catalog companies' offices."""
    offices = {city for e in load_policies(jobs_folder).values() if isinstance(e, dict) for city in e.get("cities") or {}}
    return sorted(offices | set(israel_city_spellings(jobs_folder)))


def in_place(location, places, cities=None):
    """Whether a posting's location is in Israel or one of `places`. An empty location is kept."""
    loc = place_key(location)
    # "il" counts only as the whole location: in "Chicago, IL" it is Illinois.
    if not loc or loc == "il" or re.search(r"\b(isr|tlv)\b", loc):
        return True
    if any(p and place_key(p) in loc for p in places):
        return True
    cities = israel_city_spellings() if cities is None else cities
    # Whole words only: "Lod" must not keep "Lodz".
    # Hebrew attaches "in", "to" and "the" to the city name, so those prefixes are allowed.
    return any(re.search(rf"(?<!\w)[בלהו]?{re.escape(place_key(c))}(?!\w)", loc) for c in cities)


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
        out.append({"id": j["id"], "title": j.get("text", ""), "location": with_israel(cat.get("location", ""), j.get("country")),
                    "mode": mode_of(j.get("workplaceType"), cat.get("location")), "posted": posted,
                    "link": j.get("hostedUrl", ""), "description": "\n\n".join(p for p in parts if p)})
    return out


def ashby(c):
    d = json.loads(get(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(c['id'])}"))
    return [{"id": j["id"], "title": j.get("title", ""), "location": j.get("location", ""),
             "mode": mode_of(j.get("workplaceType"), "remote" if j.get("isRemote") else ""), "posted": (j.get("publishedAt") or "")[:10],
             "link": j.get("jobUrl", ""), "description": j.get("descriptionPlain") or text_of(j.get("descriptionHtml"))}
            for j in d.get("jobs", []) if j.get("isListed", True)]


def smartrecruiters(c, keep, strict=False):
    base = f"https://api.smartrecruiters.com/v1/companies/{urllib.parse.quote(c['id'])}/postings"
    out, offset, seen, total = [], 0, 0, None
    while True:
        d = json.loads(get(f"{base}?limit=100&offset={offset}"))
        total = d.get("totalFound", 0) if total is None else total
        content = d.get("content") or []
        if not content:
            if strict and total and seen < total:
                raise ValueError(f"partial listing ({seen}/{total})")
            return out
        seen += len(content)
        for j in content:
            loc = j.get("location") or {}
            where = ", ".join(x for x in (loc.get("city"), loc.get("country")) if x)
            where = with_israel(where, loc.get("country"))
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
        offset += len(content)
        if offset >= total:
            if strict and total and seen < total:
                raise ValueError(f"partial listing ({seen}/{total})")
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
        where = with_israel(where, loc.get("country"))
        desc = "\n\n".join(f"{x.get('name', '')}\n{text_of(x.get('value'))}" for x in (j.get("details") or []))
        out.append({"id": j.get("uid", ""), "title": j.get("name", ""), "location": where,
                    "mode": mode_of(j.get("workplace_type")), "posted": (j.get("time_updated") or "")[:10],
                    "link": j.get("url_comeet_hosted_page") or j.get("url_active_page") or "", "description": desc})
    return out


def workday(c, keep, known):
    """Workday: `id` is host and data-center (nvidia.wd5), `token` the careers site (NVIDIAExternalCareerSite).
    `facet` (optional) narrows the listing to Israel: key=id1|id2 taken from `--detect <careers URL>`.
    Without it the listing is a text search for "Israel" and every posting's own country is checked."""
    host = c["id"] + ".myworkdayjobs.com"
    tenant, site = c["id"].split(".")[0], c.get("token")
    if not site:
        sys.exit(f"{c['name']}: workday needs `token` (the careers site name in the careers page address)")
    api = f"https://{host}/wday/cxs/{tenant}/{site}"
    applied = {}
    if c.get("facet"):
        key, _, ids = c["facet"].partition("=")
        applied = {key.strip(): [i.strip() for i in ids.split("|") if i.strip()]}
    out, offset, total, seen = [], 0, None, set()

    def listing(facets, offset, text):
        return json.loads(post_json(f"{api}/jobs", {"appliedFacets": facets, "limit": 20, "offset": offset, "searchText": text}))

    try:
        while total is None or offset < total:
            d = listing(applied, offset, "" if applied else "Israel")
            if total is None:  # the total is only reliable on the first page
                total = d.get("total", 0)
                if not total and not applied:
                    # Some sites write "ISR-Tel Aviv", so the text search finds nothing: pick their Israel locations.
                    found = location_facets(listing({}, 0, "").get("facets", []))
                    for key, leaves in found.items():
                        ids = [i for i, name, _ in leaves if re.search(r"israel|^isr\b", str(name), re.I)]
                        if ids:
                            applied = {key: ids}
                            d = listing(applied, 0, "")
                            total = d.get("total", 0)
                            break
            page = d.get("jobPostings") or []
            paths = [j.get("externalPath", "") for j in page]
            if not page or set(paths) <= seen:  # past the end Workday repeats the first page
                break
            seen.update(paths)
            for j in page:
                path = j.get("externalPath", "")
                jid = ((j.get("bulletFields") or [""])[0] or path.rsplit("_", 1)[-1] or path).strip()
                item = {"id": jid, "title": j.get("title", ""), "location": "Israel" if applied else j.get("locationsText", ""),
                        "mode": "", "posted": "", "link": f"https://{host}/{site}{path}", "description": ""}
                # "2 Locations" names no place: let the posting's own country decide below.
                unnamed = re.fullmatch(r"\d+ Locations", item["location"])
                if not keep({**item, "location": ""} if unnamed else item) or f"{PREFIX['workday']}-{jid}" in known:
                    continue
                info = json.loads(get(api + path)).get("jobPostingInfo") or {}
                country = (info.get("jobRequisitionLocation") or {}).get("country") or info.get("country") or {}
                if country.get("alpha2Code", "IL") != "IL":
                    continue
                where = ", ".join([info.get("location", "")] + list(info.get("additionalLocations") or []))
                if "israel" not in where.lower():
                    where += ", Israel"
                item.update({"location": where.strip(", "), "mode": mode_of(info.get("remoteType")),
                             "posted": info.get("startDate", ""), "link": info.get("externalUrl") or item["link"],
                             "description": text_of(info.get("jobDescription"))})
                out.append(item)
            offset += 20
    except OSError as e:  # blocked half way: keep what was read; the rerun fetches the rest
        c["_stopped"] = True
        print(f"[{c['name']}] stopped: {e}; kept {len(out)} read so far, run again later for the rest")
    return out


def oracle(c, keep, known, strict=False):
    """Oracle Recruiting Cloud: `id` is the host (enterpriseplatform.dell.com), `token` the site number (CX_1001,
    in data-sitenumber on the careers page), `facet` (optional) the Israel location id, `slug` (default careers)
    the site name used in the public job link."""
    host, site = c["id"], c.get("token")
    if not site:
        sys.exit(f"{c['name']}: oracle needs `token` (the site number, data-sitenumber on the careers page)")
    api = f"https://{host}/hcmRestApi/resources/latest"
    narrow = f"locationId={c['facet']}" if c.get("facet") else "keyword=Israel"
    out, offset, seen, total = [], 0, 0, None
    while total is None or offset < total:
        d = json.loads(get(f"{api}/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
                           f"&finder=findReqs;siteNumber={site},facetsList=LOCATIONS;WORKPLACE_TYPES,limit=200,offset={offset},"
                           f"{narrow},sortBy=POSTING_DATES_DESC"))
        top = (d.get("items") or [{}])[0]
        total = top.get("TotalJobsCount", 0) if total is None else total
        page = top.get("requisitionList") or []
        if not page:
            if strict and total and seen < total:
                raise ValueError(f"partial listing ({seen}/{total})")
            break
        seen += len(page)
        for j in page:
            jid = str(j.get("Id", ""))
            where = j.get("PrimaryLocation", "")
            if j.get("PrimaryLocationCountry") == "IL" and "israel" not in where.lower():
                where += ", Israel"
            item = {"id": jid, "title": j.get("Title", ""), "location": where, "mode": mode_of(j.get("WorkplaceType")),
                    "posted": j.get("PostedDate", ""), "description": "",
                    "link": f"https://{host}/hcmUI/CandidateExperience/en/sites/{c.get('slug') or 'careers'}/job/{jid}"}
            if j.get("PrimaryLocationCountry") not in (None, "", "IL") or not keep(item) or f"{PREFIX['oracle']}-{jid}" in known:
                continue
            det = json.loads(get(f"{api}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
                                 f"&finder=ById;Id=%22{urllib.parse.quote(jid)}%22,siteNumber={site}"))
            det = (det.get("items") or [det])[0]
            item["description"] = "\n\n".join(text_of(det.get(k)) for k in
                                               ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr") if det.get(k))
            out.append(item)
        offset += len(page)
    if strict and total and seen < total:
        raise ValueError(f"partial listing ({seen}/{total})")
    return out


def phenom(c, keep, known, strict=False):
    """Phenom People careers sites (e.g. careers.cisco.com): POST /widgets search + JSON-LD job detail."""
    host = re.sub(r"^https?://", "", c["id"]).strip("/")
    out, offset, total = [], 0, None
    while total is None or offset < total:
        payload = {
            "lang": "en_global", "deviceType": "desktop", "country": "global",
            "pageName": "search-results", "ddoKey": "refineSearch", "from": offset,
            "jobs": True, "counts": True, "size": 50, "siteType": "external",
            "keywords": "", "global": True, "selected_fields": {"country": ["Israel"]},
        }
        d = json.loads(post_json(f"https://{host}/widgets", payload))
        rs = d.get("refineSearch") or {}
        total = rs.get("totalHits", 0) if total is None else total
        page = (rs.get("data") or {}).get("jobs") or []
        if not page:
            if strict and total and offset < total:
                raise ValueError(f"partial listing ({offset}/{total})")
            break
        for j in page:
            jid = str(j.get("jobId") or j.get("reqId") or "")
            title = j.get("title", "")
            where = j.get("cityStateCountry") or j.get("location") or ""
            job_seq = j.get("jobSeqNo") or jid
            slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")
            link = f"https://{host}/global/en/job/{urllib.parse.quote(str(job_seq))}/{slug}"
            item = {
                "id": jid, "title": title, "location": where,
                "mode": mode_of(j.get("workLocationType"), j.get("type"), where),
                "posted": (j.get("postedDate") or "")[:10], "link": link,
                "description": text_of(j.get("descriptionTeaser")),
            }
            if not jid or not keep(item) or f"{PREFIX['phenom']}-{jid}" in known:
                continue
            try:
                page_html = get(link, accept="text/html")
                m = re.search(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', page_html, re.S | re.I)
                if m:
                    ld = json.loads(m.group(1))
                    if ld.get("description"):
                        item["description"] = text_of(ld["description"])
            except (OSError, ValueError):
                pass
            out.append(item)
        offset += len(page)
    if strict and total and offset < total:
        raise ValueError(f"partial listing ({offset}/{total})")
    return out


SYSTEMS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "comeet": comeet}

# --- config and saving

_LEVEL_WORDS = {
    "senior", "sr", "staff", "principal", "distinguished", "fellow", "lead", "leading",
    "junior", "jr", "associate", "mid", "entry", "intern", "student", "graduate",
    "head", "director", "vp", "chief", "manager", "mgr", "i", "ii", "iii", "iv", "v",
}
_ROLE_WORDS = {
    "engineer", "engineering", "development", "developer", "dev", "programmer", "architect", "architecture",
    "specialist", "analyst", "scientist", "researcher", "consultant", "technician",
    "admin", "administrator", "member", "technical", "tech",
}
_BROAD_WORDS = {
    "software", "sw", "systems", "system", "platform", "infra", "infrastructure",
    "data", "cloud", "product", "application", "applications", "it", "ai", "ml",
}


# Job boards write one role or field in several ways; data/title-aliases.json lists them, and the user's own
# title-aliases.json in the jobs folder adds to it. Add a line when title-filtered.txt shows a new wording.
_BUILDER_ROLES = ("engineer", "developer", "dev")


def _abbreviation_bodies(words, aliases):
    """Extra regex bodies for a term that is an abbreviation, or has one."""
    term = " ".join(words)
    bodies = [_term_body(full.split(), aliases) for full in aliases["abbreviations"].get(term, ())]
    for short, fulls in aliases["abbreviations"].items():
        if any(re.fullmatch(_term_body(full.split(), aliases), term, re.I) for full in fulls):
            bodies.append(re.escape(short))
    return bodies


def _phrase_re(words, aliases):
    """A regex for a phrase: words may be joined by a space or a hyphen, and same-meaning spellings match."""
    text, parts, i = " ".join(words), [], 0
    words = text.replace("-", " ").split()
    groups = sorted(((spelling.split(), group) for group in aliases["same_words"] for spelling in group),
                    key=lambda g: -len(g[0]))
    while i < len(words):
        for spelling, group in groups:
            if words[i:i + len(spelling)] == spelling:
                parts.append("(?:" + "|".join(r"[\s-]*".join(map(re.escape, g.split())) for g in group) + ")")
                i += len(spelling)
                break
        else:
            parts.append(re.escape(words[i]))
            i += 1
    return r"[\s-]+".join(parts)


def _role_re(word, aliases):
    group = next((g for g in aliases["role_families"] if word in g), None)
    return "(?:" + "|".join(map(re.escape, sorted(group, key=len, reverse=True))) + ")" if group else None


def _bounded(body):
    return r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"


def _term_body(words, aliases):
    """The regex body for a term; in a phrase the closing role word matches its whole family."""
    role = _role_re(words[-1], aliases) if len(words) >= 2 else None
    return _phrase_re(words[:-1], aliases) + r"[\s-]+" + role if role else _phrase_re(words, aliases)


def _term_pattern(term, jobs_folder=None):
    words = term.lower().split()
    if not words:
        return re.compile(_bounded(re.escape(term)), re.I)
    aliases = title_aliases(jobs_folder)
    bodies = [_term_body(words, aliases), *_abbreviation_bodies(words, aliases)]
    return re.compile(_bounded("(?:" + "|".join(bodies) + ")"), re.I)


def derive_title_matchers(titles, extra_keywords=None, jobs_folder=None):
    """Derive boundary-safe regex matchers from target_titles + extra_keywords without matching noisy words."""
    pats, seen, aliases = [], set(), title_aliases(jobs_folder)

    def add_pat(body):
        raw_re = _bounded(body)
        if raw_re not in seen:
            seen.add(raw_re)
            pats.append(re.compile(raw_re, re.I))

    for title in (titles or []):
        toks = re.findall(r"[A-Za-z0-9][A-Za-z0-9+#.&-]*", str(title).lower())
        if not toks:
            continue
        # 1. Single-token niche/domain terms
        for tok in toks:
            if len(tok) >= 2 and tok not in _LEVEL_WORDS and tok not in _ROLE_WORDS and tok not in _BROAD_WORDS:
                add_pat(_phrase_re([tok], aliases))
        # 2. Core phrase stripped of leading/trailing level words. A closing "manager" is the role, not a level.
        core = list(toks)
        while len(core) > 1 and core[0] in _LEVEL_WORDS | {"of"}:
            core.pop(0)
        while len(core) > 1 and core[-1] in _LEVEL_WORDS - {"manager", "mgr"} and core != ["technical", "lead"]:
            core.pop()
        for body in _abbreviation_bodies(core, aliases):
            add_pat(body)
        if len(core) < 2:
            continue
        builds = core[-1] in _BUILDER_ROLES
        if core in (["technical", "lead"], ["tech", "lead"]):
            add_pat(r"(?:technical|tech)\s+lead(?:er)?")
        elif builds and core[0] in ("software", "sw") and core[1:-1] in ([], ["development"]):
            add_pat(_term_body(["software", core[-1]], aliases))
        elif builds and len(core) >= 3:
            add_pat(_phrase_re(core[:-1], aliases))  # a longer title matches without its role word
        else:
            add_pat(_term_body(core, aliases))

    for kw in (extra_keywords or []):
        words = str(kw).lower().split()
        if words:
            for body in (_term_body(words, aliases), *_abbreviation_bodies(words, aliases)):
                add_pat(body)
    return pats


def load_companies(path):
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    out, cur, inside = [], None, False
    for raw in lines:
        line = re.sub(r"\s+#.*$", "", raw).rstrip()
        if not line.strip():
            continue
        if not raw.startswith((" ", "\t", "-")):
            m_inline = re.match(r"^companies:\s*\[(.*)\]\s*$", line, re.I)
            if m_inline:
                for item in m_inline.group(1).split(","):
                    name = item.strip().strip("\"'")
                    if name:
                        out.append({"name": name})
                inside = False
                continue
            inside = line.strip().lower() == "companies:"
            continue
        if not inside:
            continue
        m = re.match(r"^\s*(-\s*)?([A-Za-z_]+):\s*(.*)$", line)
        if m:
            if m.group(1):
                cur = {}
                out.append(cur)
            if cur is not None:
                cur[m.group(2).lower()] = m.group(3).strip().strip("\"'")
            continue
        m_plain = re.match(r"^\s*-\s+(.+)$", line)
        if m_plain:
            cur = {"name": m_plain.group(1).strip().strip("\"'")}
            out.append(cur)
    # Fill missing ATS details from data/israel-companies.json (or user companies.json)
    catalog = load_policies(os.path.dirname(os.path.abspath(path)))
    for c in out:
        if c.get("name"):
            entry = catalog.get(c["name"].lower()) or {}
            if isinstance(entry.get("ats"), dict):
                cat_ats = str(entry["ats"].get("ats", "")).lower()
                if not c.get("ats") or c["ats"].lower() == cat_ats:
                    for k, v in entry["ats"].items():
                        c.setdefault(k, str(v))
            elif entry.get("public_api") is False and not c.get("ats"):
                c["_no_public_api"] = True
    return out


def catalog_companies(jobs_folder=None):
    catalog = load_policies(jobs_folder)
    out = []
    for k, entry in catalog.items():
        if not k.startswith("_") and isinstance(entry.get("ats"), dict):
            c = {"name": k, **{ak: str(av) for ak, av in entry["ats"].items()}}
            out.append(c)
    return out


def config_value(path, key):
    cfg = parse_config(open(path, encoding="utf-8", errors="replace").read())
    v = cfg.get(key)
    if v is None or v == "":
        return []
    return v if isinstance(v, list) else [v]


def save(out, company, system, j):
    jid = f"{PREFIX[system]}-{j['id']}"
    postings_io.add(out, {"id": jid, "title": j["title"], "company": company, "location": j["location"],
                          "mode": j["mode"], "posted": j["posted"], "link": j["link"],
                          "source": f"{system} careers page", "body": j["description"]})
    return jid


def write_dropped(out, dropped):
    """List the positions only the title filter dropped, so a missing keyword shows up. `dropped`: {company: {id: title}}."""
    path = os.path.join(out, DROPPED_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for name in sorted(dropped, key=str.lower):
            for title in sorted(dropped[name].values(), key=str.lower):
                f.write(f"{name}\t{title}\n")
    return path


def write_location_dropped(out, moved):
    """List the positions the location filter dropped, so a spelling it misses shows up. `moved`: {company: {id: (location, title)}}."""
    path = os.path.join(out, LOCATION_DROPPED_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for name in sorted(moved, key=str.lower):
            for location, title in sorted(moved[name].values()):
                f.write(f"{name}\t{location}\t{title}\n")
    return path


def location_facets(node, key="", out=None):
    """Leaves (id, name, count) of the location facets in a Workday listing response, by facet key."""
    out = {} if out is None else out
    if isinstance(node, dict):
        k = node.get("facetParameter") or key
        vals = node.get("values")
        if isinstance(vals, list):
            for v in vals:
                if isinstance(v, dict) and v.get("id") and "values" not in v:
                    if "location" in k.lower():
                        out.setdefault(k, []).append((v["id"], v.get("descriptor", ""), v.get("count", "")))
                else:
                    location_facets(v, k, out)
    elif isinstance(node, list):
        for v in node:
            location_facets(v, key, out)
    return out


def detect_workday(url):
    m = re.search(r"https?://(([\w-]+)\.wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([\w-]+)", url)
    if not m:
        return False
    host, tenant, site = m.group(1), m.group(2), m.group(3)
    d = json.loads(post_json(f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs",
                             {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}))
    print(f"  - name: <company>\n    ats: workday\n    id: {host}\n    token: {site}\n    facet: <key>=<id>|<id>   # pick from below")
    print(f"\nLocation facets ({d.get('total', '?')} jobs in all). Use the country, or the Israeli cities, as key=id|id:")
    for key, leaves in location_facets(d.get("facets", [])).items():
        for i, name, n in leaves:
            print(f"    {key}={i}   {name} ({n})")
    return True


def detect(url):
    if detect_workday(url):
        return
    try:
        page = get(url, accept="text/html,application/xhtml+xml,*/*")
    except TypeError:  # mocked get(url) in tests
        page = get(url)
    found = []
    for system, pat in (("greenhouse", r"boards(?:-api)?\.greenhouse\.io/(?:v1/boards/|embed/job_board\?for=)?([\w-]+)"),
                        ("lever", r"jobs\.lever\.co/([\w.-]+)"), ("ashby", r"jobs\.ashbyhq\.com/([\w.-]+)"),
                        ("smartrecruiters", r"(?:jobs|careers)\.smartrecruiters\.com/([\w.-]+)"),
                        ("comeet", r"comeet\.(?:co|com)/(?:jobs|careers-api/2\.0/company)/(?:[\w.-]+/)?([0-9A-F]{2}\.[0-9A-F]{3})"),
                        ("comeet", r"company[-_]uid[\"']?\s*[:=]\s*[\"']([0-9A-F]{2}\.[0-9A-F]{3})[\"']")):
        for m in re.finditer(pat, page, re.I):
            found.append((system, m.group(1)))
    token = re.search(r"token[\"']?\s*[:=]\s*[\"']([0-9A-F]{16,})[\"']", page, re.I)
    if not found:
        print("no supported system found on that page; read it in the browser pane instead (SKILL.md, Intake)")
        return
    for system, cid in dict.fromkeys(found):
        print(f"  - name: <company>\n    ats: {system}\n    id: {cid}" + (f"\n    token: {token.group(1)}" if system == "comeet" and token else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--company", help="name(s) from the companies block, comma-separated; default all")
    ap.add_argument("--from-catalog", action="store_true", help="fetch all companies with ATS entries in data/israel-companies.json")
    ap.add_argument("--recheck", action="store_true", help="after the search, hide shortlisted careers-page postings that have closed (needs --config)")
    ap.add_argument("--out")
    ap.add_argument("--detect", help="a careers page URL: print the config entry for it")
    a = ap.parse_args()
    if a.detect:
        return detect(a.detect)
    if not a.out or (not a.config and not a.from_catalog):
        sys.exit("give --config (or --from-catalog) and --out (or --detect URL)")
    if a.recheck and not a.config:
        sys.exit("--recheck needs --config")
    refuse_inside_skill(a.out)
    os.makedirs(a.out, exist_ok=True)
    comps = load_companies(a.config) if a.config else []
    if a.from_catalog:
        seen = {c.get("name", "").lower() for c in comps}
        jf = os.path.dirname(os.path.abspath(a.config)) if a.config else None
        for c in catalog_companies(jf):
            if c["name"].lower() not in seen:
                comps.append(c)
    if a.company:
        want = {x.strip().lower() for x in a.company.split(",")}
        comps = [c for c in comps if c.get("name", "").lower() in want]
    if not comps:
        sys.exit("no companies to fetch: add a `companies:` block to the config (see this script's header)")
    places = ["israel", "ישראל"] + ([p.lower() for k in ("city", "nearby_cities", "train_cities") for p in config_value(a.config, k)] if a.config else [])
    gkw = [k.lower() for k in config_value(a.config, "careers_keywords")] if a.config else []
    derived_pats = []
    if a.config and not gkw:
        derived_pats = derive_title_matchers(
            config_value(a.config, "target_titles"),
            config_value(a.config, "extra_keywords"),
            os.path.dirname(os.path.abspath(a.config)),
        )
    cities = israeli_cities(os.path.dirname(os.path.abspath(a.config)) if a.config else None)
    total = 0
    dropped, moved = {}, {}
    known = postings_io.known_ids(a.out)
    for c in comps:
        if c.get("_no_public_api"):
            print(f"[{c.get('name')}] skipped: no public ATS API (covered by crawl_postings --no-api-only)")
            continue
        system = (c.get("ats") or "").lower()
        if system not in PREFIX or not c.get("id"):
            print(f"[{c.get('name')}] skipped: ats must be one of {', '.join(PREFIX)} and id is required")
            continue
        co_kw = [k.strip().lower() for k in c.get("keywords", "").split(",") if k.strip()]
        if co_kw:
            title_pats = [_term_pattern(k, a.config and os.path.dirname(os.path.abspath(a.config))) for k in co_kw]
        elif gkw:
            title_pats = [_term_pattern(k, os.path.dirname(os.path.abspath(a.config))) for k in gkw]
        else:
            title_pats = derived_pats
        missed = dropped.setdefault(c["name"], {})

        elsewhere = moved.setdefault(c["name"], {})
        listed = set()

        def keep(j):
            listed.add(j["id"])
            if not in_place(j["location"], places, cities):
                elsewhere[j["id"]] = (" ".join(j["location"].split()), " ".join(j["title"].split()))
                return False
            if title_pats and not any(p.search(j["title"]) for p in title_pats):
                missed[j["id"]] = " ".join(j["title"].split())
                return False
            return True

        try:
            if system == "smartrecruiters":
                jobs = smartrecruiters(c, keep)
            elif system in ("workday", "oracle", "phenom"):
                fn = {"workday": workday, "oracle": oracle, "phenom": phenom}[system]
                jobs = fn(c, keep, known)  # fetch details only for new, kept postings
            else:
                jobs = [j for j in SYSTEMS[system](c) if keep(j)]
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"[{c['name']}] failed: {e}")
            continue
        new = 0
        for j in jobs:
            jid = f"{PREFIX[system]}-{j['id']}"
            if jid in known:
                continue
            if len(re.findall(r"\w+", j["description"])) < 12:
                j["description"] += "\n\n(description incomplete: read it at the link)"
            known.add(save(a.out, c["name"], system, j))
            new += 1
        total += new
        print(f"[{c['name']}] {system}: kept {len(jobs)}, new {new}, dropped by title {len(missed)}, by location {len(elsewhere)}")
        if not listed and not c.pop("_stopped", False):
            print(f"[{c['name']}] warning: the careers site listed no positions; check `id`, `token` and `facet` (--detect)")
    print(f"total new postings: {total}")
    path = write_dropped(a.out, dropped)
    n_dropped = sum(len(v) for v in dropped.values())
    if n_dropped:
        print(f"dropped by title: {n_dropped} (listed in {path}; add a missing term to extra_keywords in the config)")
    path = write_location_dropped(a.out, moved)
    n_moved = sum(len(v) for v in moved.values())
    if n_moved:
        print(f"dropped by location: {n_moved} (listed in {path})")
    if a.recheck:
        import recheck_open
        recheck_open.recheck(os.path.dirname(os.path.abspath(a.config)), "careers", a.config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
