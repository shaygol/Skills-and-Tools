#!/usr/bin/env python3
"""Check whether the shortlisted postings (Apply, Apply-Pending, Maybe) still accept applications, and hide the
closed ones by adding them to <jobs folder>/Triage/dismissed.json. Standard library only.

    python recheck_open.py --jobs-folder DIR                    # LinkedIn and careers pages
    python recheck_open.py --jobs-folder DIR --source careers   # careers pages only

The search scripts run it after a search when given --recheck: crawl_postings.py for LinkedIn postings,
fetch_careers.py for careers-page postings. Tracked applications are left alone. A posting is hidden only on a
clear answer; a failed request or an empty listing counts as "not checked". Telegram and WhatsApp postings have
no page that can be checked reliably, so they are only counted.
"""
import argparse, datetime, json, os, random, sys, time, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_index
import crawl_postings
import fetch_careers
import serve_dashboard
from _common import maybe_rebuild_index, refuse_inside_skill

OPEN_VERDICTS = {"Apply", "Apply-Pending", "Maybe"}
SYSTEM_OF = {prefix: system for system, prefix in fetch_careers.PREFIX.items()}
WORKERS = 8  # companies checked at the same time; each company still gets one request at a time
MIN_FOR_GUARD = 5


def _json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def shortlisted(jobs_folder):
    """Rows whose newest verdict is open, without dismissed postings and tracked applications."""
    triage = Path(jobs_folder) / "Triage"
    runs = [d for d in triage.iterdir() if d.is_dir() and d.name != "_all"] if triage.is_dir() else []
    verdicts, rows = {}, {}
    for run in sorted(runs, key=build_index._run_sort_key, reverse=True):
        for jid, v in _json(run / "verdicts.json", {}).items():
            verdicts.setdefault(jid, v.get("verdict"))
        for r in _json(run / "prefilter.json", {}).get("rows", []):
            rows.setdefault(r["id"], r)
    skip = set(serve_dashboard.load_dismissed(Path(jobs_folder)))
    skip |= {a.get("job_id") for a in build_index._load_applications(Path(jobs_folder))}
    return [r for jid, r in rows.items() if verdicts.get(jid) in OPEN_VERDICTS and jid not in skip]


def check_linkedin(rows, delay=3.0, base=crawl_postings.BASE):
    """{id: True when closed, False when open}. Stops at the first sign that the site pushes back."""
    out = {}
    for n, r in enumerate(rows):
        if n:
            time.sleep(delay + random.uniform(0, delay / 2))
        try:
            page = crawl_postings.fetch(f"{base}/jobPosting/{r['id']}")
        except crawl_postings.Blocked as e:
            print(f"[recheck linkedin] stopped: {e}; run again later for the rest")
            break
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                out[r["id"]] = True
            else:
                print(f"[recheck linkedin] {r['id']} not checked: HTTP {e.code}")
            continue
        except (OSError, ValueError) as e:
            print(f"[recheck linkedin] {r['id']} not checked: {e}")
            continue
        if not page:  # 404/410: the posting was removed
            out[r["id"]] = True
        elif "top-card-layout__title" in page:
            out[r["id"]] = crawl_postings.parse_detail(page)["closed"]
    return out


def _workday_closed(company, link):
    host, site = company["id"] + ".myworkdayjobs.com", company["token"]
    path = urllib.parse.urlsplit(link).path
    if f"/{site}/" not in path:
        raise ValueError(f"unexpected posting link {link}")
    url = f"https://{host}/wday/cxs/{company['id'].split('.')[0]}/{site}/{path.split(f'/{site}/', 1)[1]}"
    try:
        info = json.loads(fetch_careers.get(url)).get("jobPostingInfo")
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return True
        raise
    if not info:
        raise ValueError("no posting in the answer")
    return info.get("canApply") is False or info.get("posted") is False


def _listed_ids(system, company):
    """IDs of every position the company lists now. Raises when the listing fails or is empty."""
    if system in fetch_careers.SYSTEMS:
        ids = {str(j["id"]) for j in fetch_careers.SYSTEMS[system](company)}
    else:
        ids = set()

        def note(item):  # record the id and decline it, so no detail page is fetched
            ids.add(str(item["id"]))
            return False

        if system == "smartrecruiters":
            fetch_careers.smartrecruiters(company, note, strict=True)
        else:
            {"oracle": fetch_careers.oracle, "phenom": fetch_careers.phenom}[system](company, note, set(), strict=True)
    if not ids:
        raise ValueError("the listing is empty")
    return ids


def check_company(system, company, rows):
    out = {}
    try:
        if system == "workday":
            for r in rows:
                out[r["id"]] = _workday_closed(company, r["link"])
        else:
            listed = _listed_ids(system, company)
            out = {r["id"]: r["id"].split("-", 1)[1] not in listed for r in rows}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"[recheck {company.get('name')}] {len(rows) - len(out)} not checked: {e}")
    return out


def check_careers(rows, companies):
    """`companies`: entries with name, ats, id (as fetch_careers uses them); the first entry of a name wins."""
    by_name = {}
    for c in companies:
        by_name.setdefault(((c.get("ats") or "").lower(), (c.get("name") or "").lower()), c)
    groups = {}
    for r in rows:
        groups.setdefault((SYSTEM_OF[r["id"].split("-", 1)[0]], r["company"].lower()), []).append(r)
    out, jobs = {}, []
    with ThreadPoolExecutor(WORKERS) as pool:
        for key, group in groups.items():
            company = by_name.get(key)
            if not company or not company.get("id") or (key[0] in ("workday", "oracle", "comeet") and not company.get("token")):
                print(f"[recheck {group[0]['company']}] {len(group)} not checked: no {key[0]} details in the config or catalog")
                continue
            jobs.append(pool.submit(check_company, key[0], company, group))
        for j in jobs:
            out.update(j.result())
    return out


def recheck(jobs_folder, source="all", config=None, delay=3.0, base=crawl_postings.BASE):
    """Check, hide the closed postings, rebuild the pages. Returns the rows that were hidden."""
    refuse_inside_skill(jobs_folder)
    rows = shortlisted(jobs_folder)
    linkedin = [r for r in rows if r["id"].isdigit()]
    careers = [r for r in rows if r["id"].split("-", 1)[0] in SYSTEM_OF]
    other = len(rows) - len(linkedin) - len(careers)
    config = config or os.path.join(str(jobs_folder), "job-kit.config.md")
    checks = []
    if source in ("all", "careers"):
        companies = fetch_careers.load_companies(config) if os.path.isfile(config) else []
        checks.append(("careers", careers, lambda: check_careers(careers, companies + fetch_careers.catalog_companies(str(jobs_folder)))))
    if source in ("all", "linkedin"):
        checks.append(("linkedin", linkedin, lambda: check_linkedin(linkedin, delay, base)))
    closed = []
    with ThreadPoolExecutor(2) as pool:
        for name, group, future in [(n, g, pool.submit(f)) for n, g, f in checks]:
            result = future.result()
            hits = [r for r in group if result.get(r["id"])]
            print(f"[recheck {name}] {len(group)} shortlisted, {len(result)} checked, {len(hits)} closed")
            if len(hits) == len(result) >= MIN_FOR_GUARD:
                print(f"[recheck {name}] every posting looks closed, so the site has probably changed; nothing was hidden")
                continue
            closed += hits
    if source == "all" and other:
        print(f"[recheck] {other} from other sources (Telegram, WhatsApp) cannot be checked")
    if closed:
        today = datetime.date.today().isoformat()
        dismissed = serve_dashboard.load_dismissed(Path(jobs_folder))
        for r in closed:
            dismissed.setdefault(r["id"], {"date": today, "title": r["title"], "company": r["company"],
                                           "reason": f"Closed: not accepting applications (checked {today})"})
            print(f"  closed: {r['title']}, {r['company']} ({r['link']})")
        serve_dashboard.save_dismissed(Path(jobs_folder), dismissed)
        # Rebuild per-run jobs.html pages that contain any newly hidden posting, then rebuild the hub.
        closed_ids = {r["id"] for r in closed}
        triage = Path(jobs_folder) / "Triage"
        apps_file = Path(jobs_folder) / "Applications" / "applications.json"
        if triage.is_dir():
            import build_results_page
            for sub in triage.iterdir():
                if not sub.is_dir() or sub.name.startswith("_"):
                    continue
                pf_path = sub / "prefilter.json"
                if not pf_path.is_file() or (not (sub / "jobs.html").is_file() and not (sub / "shortlist.html").is_file()):
                    continue
                rows_in_run = _json(pf_path, {}).get("rows", [])
                if not any(r.get("id") in closed_ids for r in rows_in_run):
                    continue
                argv_bak = sys.argv
                sys.argv = [
                    "build_results_page", "--prefilter", str(pf_path),
                    "--jobs-folder", str(jobs_folder),
                    "--out", str(sub / "jobs.html"), "--title", sub.name,
                ]
                ver_path = sub / "verdicts.json"
                if ver_path.is_file():
                    sys.argv += ["--verdicts", str(ver_path)]
                if apps_file.is_file():
                    sys.argv += ["--applications", str(apps_file)]
                try:
                    build_results_page.main()
                except SystemExit:
                    pass
                finally:
                    sys.argv = argv_bak
        maybe_rebuild_index(str(jobs_folder))
    return closed


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs-folder", required=True)
    ap.add_argument("--config", help="default: job-kit.config.md in the jobs folder")
    ap.add_argument("--source", choices=["all", "linkedin", "careers"], default="all")
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between LinkedIn requests (plus up to 50%% jitter)")
    a = ap.parse_args()
    if not (Path(a.jobs_folder) / "Triage").is_dir():
        sys.exit(f"no Triage folder in {a.jobs_folder}")
    recheck(a.jobs_folder, a.source, a.config, a.delay)
    return 0


if __name__ == "__main__":
    sys.exit(main())
