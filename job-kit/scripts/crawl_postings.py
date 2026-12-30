#!/usr/bin/env python3
"""Fetch every posting of a LinkedIn job search and save each one as a Markdown file in the
format triage_prefilter.py reads. Standard library only, self-contained.

It reads LinkedIn's public, logged-out job pages (the same ones a signed-out browser gets).
LinkedIn's terms forbid automated access: use it for your own job search, at a moderate pace.
It never logs in, never sends cookies and never applies to anything. It stops if the site
pushes back, saves as it goes, and can be rerun to resume.

    python crawl_postings.py --url "<your LinkedIn job search URL>" --out DIR
    python crawl_postings.py --keywords "Senior Software Engineer" --location Israel --jobage 30 --out DIR
    python crawl_postings.py --config job-kit.config.md --search all --out DIR

Filters taken from --url: keywords, location, geoId, f_TPR (recency), f_WT (work type),
distance. --search reads named searches from the config's `searches:` block (one name, a
comma-separated list, or "all"); several searches share one output folder and duplicates are
skipped. Flags given explicitly override the URL and the saved search.
"""
import argparse, html, json, os, random, re, sys, time
import urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import postings_io
from _common import load_policies, parse_config, refuse_inside_skill

BASE = "https://www.linkedin.com/jobs-guest/jobs/api"
UA = "Mozilla/5.0 (compatible; job-kit-triage/1.0; personal job search)"
WT = {"1": "Onsite", "2": "Remote", "3": "Hybrid"}


class Blocked(Exception):
    pass


def fetch(url, timeout=20, tries=4):
    delay = 5.0
    for n in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if "authwall" in r.geturl() or "/login" in r.geturl():
                    raise Blocked("redirected to a sign-in wall")
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return ""
            if e.code in (403, 999):
                raise Blocked(f"HTTP {e.code} (bot check)")
            if e.code == 429 or e.code >= 500:
                wait = delay
                ra = e.headers.get("Retry-After") if getattr(e, "headers", None) else None
                if ra:
                    try:
                        wait = max(wait, min(float(ra), 60.0))
                    except ValueError:
                        pass
                time.sleep(wait + random.uniform(0, 2.0))
                delay = min(delay * 2, 60.0)
                continue
            raise
        except urllib.error.URLError:
            time.sleep(delay)
            delay = min(delay * 2, 60.0)
    raise Blocked("repeated failures or rate limiting")


def text_of(fragment):
    s = re.sub(r"(?is)<(script|style|template)\b.*?</\1>", "", fragment)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</ul>|</h\d>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "\n- ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[​-‏ -‮⁠﻿\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def grab(chunk, cls, attr=None):
    m = re.search(r'class="[^"]*\b' + re.escape(cls) + r'\b[^"]*"[^>]*>(.*?)</', chunk, re.S)
    return text_of(m.group(1)) if m else ""


def parse_cards(page):
    out = []
    for chunk in re.split(r'data-entity-urn="urn:li:jobPosting:', page)[1:]:
        m = re.match(r"(\d+)", chunk)
        if not m:
            continue
        d = re.search(r'job-search-card__listdate[^"]*"[^>]*datetime="([^"]+)"', chunk)
        out.append({"id": m.group(1), "title": grab(chunk, "base-search-card__title"),
                    "company": grab(chunk, "base-search-card__subtitle"),
                    "location": grab(chunk, "job-search-card__location"), "date": d.group(1) if d else ""})
    return [c for c in out if c["title"]]


def parse_detail(page):
    d = {}
    m = re.search(r'class="[^"]*show-more-less-html__markup[^"]*"[^>]*>(.*?)</div>', page, re.S) or \
        re.search(r'class="[^"]*description__text[^"]*"[^>]*>(.*?)</section>', page, re.S)
    d["description"] = text_of(m.group(1)) if m else ""
    top = page.split("show-more-less-html")[0]
    # A paused job ("Not currently accepting applications" when signed in) shows no notice on the
    # public page; its Apply control is just missing.
    no_apply = "top-card-layout__title" in page and "apply-link" not in page
    d["closed"] = no_apply or bool(re.search(r"closed-job|no longer accepting applications", top, re.I))
    for key, label in (("seniority", "Seniority level"), ("employmentType", "Employment type"),
                       ("jobFunction", "Job function"), ("industries", "Industries")):
        m = re.search(re.escape(label) + r".*?description__job-criteria-text[^>]*>(.*?)</span>", page, re.S | re.I)
        d[key] = text_of(m.group(1)) if m else ""
    return d


def save(out, job, mode):
    jid = job["id"]
    facts = [f"{k}: {job[k]}" for k in ("seniority", "employmentType", "jobFunction", "industries") if job.get(k)]
    body = job["description"].strip()
    if facts:
        body += "\n\n## Listing facts\n" + "\n".join("- " + f for f in facts)
    postings_io.add(out, {"id": jid, "title": job["title"], "company": job["company"], "location": job["location"],
                          "mode": mode, "posted": job["date"], "link": f"https://www.linkedin.com/jobs/view/{jid}/",
                          "source": "LinkedIn", "body": body})


def prior_known_ids(jobs_folder):
    """Return job IDs already saved in any Triage/*/postings folder or dismissed in Triage/dismissed.json."""
    out = set()
    if not jobs_folder:
        return out
    triage = os.path.join(jobs_folder, "Triage")
    if os.path.isdir(triage):
        for entry in os.listdir(triage):
            pdir = os.path.join(triage, entry, "postings")
            if os.path.isdir(pdir):
                out |= postings_io.known_ids(pdir)
    dis = os.path.join(triage, "dismissed.json")
    if os.path.isfile(dis):
        try:
            d = json.load(open(dis, encoding="utf-8"))
            if isinstance(d, dict):
                out |= {str(k) for k in d}
        except (OSError, ValueError):
            pass
    return out


def _compact_place(s):
    return re.sub(r"[^a-z0-9\u0590-\u05ff]+", "", (s or "").lower())


def location_matcher(config_path):
    """Conservative card-level location filter: keep workable cities, remote, district/country-only,
    or non-ASCII cards; skip only cards that explicitly name a different ASCII city before fetching detail."""
    if not config_path or not os.path.isfile(config_path):
        return None
    cfg = parse_config(open(config_path, encoding="utf-8", errors="replace").read())
    workable = []
    for key in ("city", "nearby_cities", "train_cities"):
        val = cfg.get(key)
        if isinstance(val, str) and val.strip():
            workable.append(val.strip())
        elif isinstance(val, list):
            workable.extend(str(x).strip() for x in val if str(x).strip())
    if not workable:
        return None
    tokens = {_compact_place(w) for w in workable if _compact_place(w)}
    market = _compact_place(str(cfg.get("market") or ""))
    broad_first = ("district", "area", "region", "metropolitan", "country", "state")
    country_names = {market, "israel", "unitedstates", "usa", "uk", "unitedkingdom", "germany", "canada", "europe"} - {""}
    ascii_only_cfg = all(all(ord(ch) < 128 for ch in t) for t in tokens)

    def keep(loc):
        raw = (loc or "").strip()
        if not raw:
            return True
        low = raw.lower()
        if "remote" in low:
            return True
        # Keep non-ASCII locations (e.g. Hebrew city names) when config cities are ASCII.
        if ascii_only_cfg and any(ord(ch) >= 128 for ch in raw):
            return True
        comp = _compact_place(raw)
        if comp in country_names or any(t in comp for t in tokens):
            return True
        first_raw = raw.split(",")[0].strip().lower()
        if any(w in first_raw for w in broad_first):
            return True
        if _compact_place(first_raw) in country_names:
            return True
        return False

    return keep


def company_matcher(jobs_folder=None, no_api_only=False, catalog_only=False):
    """Return a predicate(company_name) for --catalog-only and/or --no-api-only.

    - --no-api-only (alone): skip catalog companies that have a public ATS API, keeping both
      no-API catalog companies and startups not in the catalog.
    - --catalog-only: keep only companies listed in israel-companies.json (combined with
      --no-api-only, keeps only no-API catalog companies).
    """
    catalog = load_policies(jobs_folder)
    api_pats, all_pats = [], []
    for key, entry in catalog.items():
        if key.startswith("_") or not isinstance(entry, dict):
            continue
        norm = re.sub(r"\s+(?:inc|ltd|corp|llc)\.?$", "", key.strip()).strip()
        if not norm:
            continue
        pat = re.compile(rf"(?<!\w){re.escape(norm)}(?!\w)", re.I)
        has_api = entry.get("public_api") is not False and isinstance(entry.get("ats"), dict)
        if has_api:
            api_pats.append(pat)
        all_pats.append(pat)

    def keep(name):
        if not name:
            return not catalog_only
        if no_api_only and any(p.search(name) for p in api_pats):
            return False
        if catalog_only:
            return any(p.search(name) for p in all_pats)
        return True

    return keep


_MAJOR_HUBS = ("tel aviv", "haifa", "jerusalem", "herzliya", "petah tikva")
_NICHE_WORDS = ("embedded", "firmware", "networking", "network", "c++", "kernel", "driver", "silicon", "asic", "sonic", "sai", "ai", "ml", "llm", "storage", "security")


def _or_chunks(clauses, max_len=150, max_items=4):
    chunks, cur = [], []
    for c in dict.fromkeys(clauses):
        q = f'"{c}"' if " " in c and not c.startswith('"') else c
        cand = " OR ".join(cur + [q])
        if cur and (len(cand) > max_len or len(cur) >= max_items):
            chunks.append(" OR ".join(cur))
            cur = [q]
        else:
            cur.append(q)
    if cur:
        chunks.append(" OR ".join(cur))
    return chunks


def _pick_train_hubs(home_city, train_cities, max_hubs=2):
    """Deduplicate train_cities into 1-2 major hubs so LinkedIn searches stay inside rate-limit budget."""
    if not train_cities:
        return []
    home_l = (home_city or "").strip().lower()
    cands = [c.strip() for c in train_cities if c and c.strip() and c.strip().lower() != home_l]
    # Prefer major hubs first; if Tel Aviv is present, it covers nearby Lod/Ramla/Mazkeret Batya within 15 miles.
    ranked = sorted(cands, key=lambda c: (0 if any(h in c.lower() for h in _MAJOR_HUBS) else 1, c.lower()))
    hubs = []
    for c in ranked:
        cl = c.lower()
        if any("tel aviv" in h.lower() for h in hubs) and cl in ("lod", "ramla", "mazkeret batya", "petah tikva", "ramat gan", "holon", "bnei brak"):
            continue
        hubs.append(c)
        if len(hubs) >= max_hubs:
            break
    return hubs


def target_searches(config_path, location=None, jobage=None, worktype=None):
    """Build compact Boolean-OR LinkedIn searches from target_titles + city + train_cities."""
    cfg = parse_config(open(config_path, encoding="utf-8", errors="replace").read())
    titles = cfg.get("target_titles") or []
    if isinstance(titles, str):
        titles = [titles]
    titles = [str(t).strip() for t in titles if str(t).strip()]
    if not titles:
        return []

    country = "Israel" if str(cfg.get("market") or "israel").lower() == "israel" else str(cfg.get("market") or "")
    city = str(cfg.get("city") or "").strip()
    nearby = cfg.get("nearby_cities") or []
    train = cfg.get("train_cities") or []
    if isinstance(train, str):
        train = [train]

    # Simple fallback when caller overrides --location or config has no city
    if location or not city:
        loc = location or country or "Israel"
        age = str(jobage or "7")
        out = []
        for idx, q in enumerate(_or_chunks(titles), 1):
            s = {"name": f"target-{idx}" if len(titles) > 1 else (re.sub(r"[^a-z0-9]+", "-", titles[0].lower()).strip("-") or "target"),
                 "keywords": q, "location": loc, "jobage": age}
            if worktype:
                s["worktype"] = worktype
            out.append(s)
        return out

    general, niche = [], []
    for t in titles:
        if any(w in t.lower() for w in _NICHE_WORDS):
            niche.append(t)
        else:
            general.append(t)

    out = []
    # 1. Home city (+ nearby within 25 miles): compact OR query
    home_loc = f"{city}, {country}" if country and country.lower() not in city.lower() else city
    home_clauses = []
    for t in titles:
        short = re.sub(r"^(?:Senior|Staff|Principal)\s+", "", t, flags=re.I).strip()
        home_clauses.append(short or t)
    for idx, q in enumerate(_or_chunks(home_clauses, max_len=150, max_items=5)[:2], 1):
        s = {"name": f"home-{idx}", "keywords": q, "location": home_loc, "jobage": str(jobage or "14")}
        if nearby:
            s["distance"] = "25"
        if worktype:
            s["worktype"] = worktype
        out.append(s)

    # 2. Train hubs (1-2 major hubs, 15-mile radius): keep seniority to avoid junior noise
    for hub in _pick_train_hubs(city, train, max_hubs=2):
        hub_loc = f"{hub}, {country}" if country and country.lower() not in hub.lower() else hub
        hub_titles = general or titles[:4]
        for idx, q in enumerate(_or_chunks(hub_titles, max_len=150, max_items=4)[:1], 1):
            slug = re.sub(r"[^a-z0-9]+", "-", hub.lower()).strip("-")
            s = {"name": f"hub-{slug}", "keywords": q, "location": hub_loc, "distance": "15", "jobage": str(jobage or "7")}
            if worktype:
                s["worktype"] = worktype
            out.append(s)

    # 3. Country-wide niche queries (Embedded/Firmware/Networking/C++/AI Systems)
    if niche:
        for idx, q in enumerate(_or_chunks(niche, max_len=150, max_items=4)[:2], 1):
            s = {"name": f"niche-{idx}", "keywords": q, "location": country or "Israel", "jobage": str(jobage or "14")}
            if worktype:
                s["worktype"] = worktype
            out.append(s)
    return out


SEARCH_KEYS = {"keywords", "location", "geoid", "jobage", "worktype", "distance", "url"}


def load_searches(path):
    """Read the `searches:` block of the config: a list of `- name: x` items, each followed by
    indented `key: value` lines (keywords, location, geoid, jobage, worktype, distance, url)."""
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    out, cur, inside = [], None, False
    for raw in lines:
        line = re.sub(r"\s+#.*$", "", raw).rstrip()
        if not line.strip():
            continue
        if not raw.startswith((" ", "\t", "-")):
            inside = line.strip().lower() == "searches:"
            continue
        if not inside:
            continue
        m = re.match(r"^\s*(-\s*)?([A-Za-z_]+):\s*(.*)$", line)
        if not m:
            continue
        key, val = m.group(2).lower(), m.group(3).strip().strip("\"'")
        if m.group(1):
            cur = {}
            out.append(cur)
        if cur is not None and (key == "name" or key in SEARCH_KEYS):
            cur[key] = val
    for i, s in enumerate(out, 1):
        s.setdefault("name", f"search-{i}")
    return out


def pick_searches(all_s, which):
    if which.strip().lower() == "all":
        return all_s
    names = [w.strip().lower() for w in which.split(",") if w.strip()]
    by = {s["name"].lower(): s for s in all_s}
    missing = [n for n in names if n not in by]
    if missing:
        sys.exit(f"no saved search named {', '.join(missing)}; saved: {', '.join(by) or 'none'}")
    return [by[n] for n in names]


def filters(a, saved=None):
    saved = saved or {}
    url = a.url or saved.get("url")
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()} if url else {}
    pick = lambda flag, key, qkey: flag or saved.get(key) or q.get(qkey)
    jobage, worktype = a.jobage or saved.get("jobage"), (a.worktype or saved.get("worktype") or "").lower()
    if worktype and worktype not in ("onsite", "remote", "hybrid"):
        sys.exit(f"worktype must be onsite, remote or hybrid, not {worktype!r}")
    f = {"keywords": pick(a.keywords, "keywords", "keywords"), "location": pick(a.location, "location", "location"),
         "geoId": pick(a.geoid, "geoid", "geoId"), "distance": pick(a.distance, "distance", "distance"),
         "f_TPR": (f"r{int(jobage) * 86400}" if jobage else q.get("f_TPR")),
         "f_WT": ({"onsite": "1", "remote": "2", "hybrid": "3"}[worktype] if worktype else q.get("f_WT"))}
    if not (f["location"] or f["geoId"]):
        sys.exit("need a location or a geoId (give --url, --location, --geoid or a saved search with one)")
    if f["distance"]:
        f["distance"] = str(int(float(f["distance"])))
    return {k: v for k, v in f.items() if v}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", help="your LinkedIn job search URL; its filters are used")
    ap.add_argument("--keywords")
    ap.add_argument("--location")
    ap.add_argument("--geoid")
    ap.add_argument("--jobage", help="days (1, 7, 14, 30); becomes f_TPR")
    ap.add_argument("--worktype", choices=["onsite", "remote", "hybrid"])
    ap.add_argument("--distance")
    ap.add_argument("--config", help="job-kit.config.md with a `searches:` block")
    ap.add_argument("--search", help="saved search name(s) from the config, comma-separated, or 'all'")
    ap.add_argument("--from-targets", action="store_true", help="build searches from target_titles in --config")
    ap.add_argument("--catalog-only", action="store_true", help="keep only companies present in israel-companies.json")
    ap.add_argument("--no-api-only", action="store_true", help="skip catalog companies that have a public ATS API (keeps non-catalog startups)")
    ap.add_argument("--list-searches", action="store_true", help="print the saved searches and exit")
    ap.add_argument("--recheck", action="store_true", help="after the search, hide shortlisted LinkedIn postings that have closed (needs --config)")
    ap.add_argument("--out")
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between requests (plus up to 50%% jitter)")
    ap.add_argument("--max-pages", type=int, help="optional cap; default none, until results end")
    ap.add_argument("--max-errors", type=int, default=3)
    ap.add_argument("--base", default=BASE, help=argparse.SUPPRESS)
    a = ap.parse_args()
    saved = load_searches(a.config) if a.config else []
    if a.list_searches:
        for s_ in saved:
            print(s_["name"] + ": " + ", ".join(f"{k}={v}" for k, v in s_.items() if k != "name"))
        return 0
    if not a.out:
        sys.exit("--out is required")
    if a.recheck and not a.config:
        sys.exit("--recheck needs --config")
    refuse_inside_skill(a.out)
    if a.from_targets:
        if not a.config:
            sys.exit("--from-targets needs --config")
        ts = target_searches(a.config, location=a.location, jobage=a.jobage, worktype=a.worktype)
        if not ts:
            sys.exit("no target_titles found in --config")
        runs = [(s_["name"], filters(a, s_)) for s_ in ts]
    elif a.search:
        if not a.config:
            sys.exit("--search needs --config")
        if a.search.strip().lower() == "all" and not saved:
            ts = target_searches(a.config, location=a.location, jobage=a.jobage, worktype=a.worktype)
            if not ts:
                sys.exit("no searches or target_titles found in --config")
            runs = [(s_["name"], filters(a, s_)) for s_ in ts]
        else:
            runs = [(s_["name"], filters(a, s_)) for s_ in pick_searches(saved, a.search)]
    else:
        runs = [("", filters(a))]
    jf = os.path.dirname(os.path.abspath(a.config)) if a.config else None
    keep_co = company_matcher(jf, no_api_only=a.no_api_only, catalog_only=a.catalog_only) if (a.catalog_only or a.no_api_only) else None
    keep_loc = location_matcher(a.config) if a.config else None
    prior_ids = prior_known_ids(jf)
    os.makedirs(a.out, exist_ok=True)
    total, blocked = 0, False
    for idx, (name, params) in enumerate(runs):
        if idx > 0 and a.delay > 0:
            time.sleep(a.delay + random.uniform(0, a.delay / 2))
        saved_n, msg, blocked = crawl(a, params, name, keep_co, keep_loc, prior_ids)
        total += saved_n
        print(f"[{name or 'search'}] {msg}")
        if blocked:
            left = [n for n, _ in runs[idx + 1:]]
            if left:
                print(f"not run, because the site pushed back: {', '.join(left)}")
            break
    if len(runs) > 1:
        print(f"total saved={total}")
    if a.recheck and blocked:
        print("recheck not run, because the site pushed back")
    elif a.recheck:
        import recheck_open
        recheck_open.recheck(jf, "linkedin", a.config, a.delay, a.base)
    return 0


def crawl(a, params, name, keep_company=None, keep_location=None, prior_ids=None):
    mode = WT.get((params.get("f_WT") or "").split(",")[0], "")
    key = re.sub(r"[^\w-]", "_", name)[:40] if name else ""
    sp = os.path.join(a.out, f"crawl-state{'-' + key if key else ''}.json")
    state = json.load(open(sp)) if os.path.exists(sp) else {"next_page": 1, "saved": 0, "closed": 0}
    if state.get("params") not in (None, params):
        state = {"next_page": 1, "saved": 0, "closed": 0}
    state["params"] = params

    def pause():
        time.sleep(a.delay + random.uniform(0, a.delay / 2))

    known = postings_io.known_ids(a.out) | (set(prior_ids) if prior_ids else set())
    use_loc = keep_location if mode != "Remote" else None
    page, errors, skipped_loc, skipped_places, stop, blocked = state["next_page"], 0, 0, set(), "results ended", False
    try:
        while not (a.max_pages and page > a.max_pages):
            url = f"{a.base}/seeMoreJobPostings/search?" + urllib.parse.urlencode({**params, "start": (page - 1) * 10})
            cards = parse_cards(fetch(url))
            if not cards:
                break
            for c in cards:
                if c["id"] in known:
                    continue
                if keep_company and not keep_company(c["company"]):
                    continue
                if use_loc and not use_loc(c["location"]):
                    skipped_loc += 1
                    skipped_places.add((c["location"] or "").split(",")[0].strip())
                    continue
                pause()
                det = parse_detail(fetch(f"{a.base}/jobPosting/{c['id']}"))
                if det["closed"]:
                    state["closed"] += 1
                    continue
                if not det["description"]:
                    errors += 1
                    print(f"no description for {c['id']}", file=sys.stderr)
                    if errors >= a.max_errors:
                        raise Blocked("descriptions are not coming back")
                    continue
                errors = 0
                save(a.out, {**c, **det}, mode)
                known.add(c["id"])
                state["saved"] += 1
            page += 1
            state["next_page"] = page
            json.dump(state, open(sp, "w"))
            pause()
        else:
            stop = "reached --max-pages"
    except Blocked as e:
        stop, blocked = f"stopped: {e}; run again later to resume", True
    json.dump(state, open(sp, "w"))
    if state["closed"] >= 5 and state["saved"] == 0:
        print(f"[warn] all {state['closed']} postings looked closed; LinkedIn apply-link markup may have changed", file=sys.stderr)
    places = ", ".join(sorted(p for p in skipped_places if p)[:6])
    loc_note = f" skipped_loc={skipped_loc}" + (f" ({places})" if places else "") if skipped_loc else ""
    return state["saved"], f"saved={state['saved']} closed={state['closed']}{loc_note} next_page={state['next_page']} {stop}", blocked


if __name__ == "__main__":
    sys.exit(main())
