#!/usr/bin/env python3
"""Verify live ATS endpoints in data/israel-companies.json and extract Israeli cities.

Maintenance tool for the skill's company catalog (not run automatically during Triage).

Usage:
  python verify_companies.py --in data/israel-companies.json --report
  python verify_companies.py --in data/israel-companies.json --out data/israel-companies.json --prune-dead
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

UA = "job-kit-triage/1.0 (personal job search)"
SKILL_DATA = Path(__file__).resolve().parent.parent / "data"


def load_city_matchers(companies: dict) -> tuple[re.Pattern, list[tuple[re.Pattern, str]]]:
    """Build city regexes dynamically from data/israel-rail.md and existing catalog city keys."""
    cities: set[str] = set()
    rail = SKILL_DATA / "israel-rail.md"
    if rail.is_file():
        for line in rail.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^- ([^:]+):", line)
            if m:
                cities.add(m.group(1).strip())
    for entry in companies.values():
        if isinstance(entry, dict) and isinstance(entry.get("cities"), dict):
            cities.update(c.strip() for c in entry["cities"] if c.strip())

    city_map: list[tuple[re.Pattern, str]] = []
    parts = [r"israel", r"\btlv\b"]
    for cname in sorted(cities):
        pat_txt = re.escape(cname).replace(r"\'", "'?").replace(r"\ ", r"[\s-]?")
        city_map.append((re.compile(rf"\b{pat_txt}\b", re.I), cname))
        parts.append(rf"\b{pat_txt}\b")
    israel_re = re.compile("|".join(parts), re.I)
    return israel_re, city_map


def _curl_fallback(req: urllib.request.Request, timeout: int) -> str | None:
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if not curl:
        return None
    cmd = [curl, "-4", "-L", "-s", "-S", "--max-time", str(timeout)]
    for k, v in req.header_items():
        cmd.extend(["-H", f"{k}: {v}"])
    if req.data is not None:
        cmd.extend(["-X", req.get_method() or "POST", "--data-raw", req.data.decode("utf-8", "replace")])
    cmd.append(req.full_url)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.stdout if proc.returncode == 0 and proc.stdout else None


def get_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, OSError):
        fb = _curl_fallback(req, timeout)
        if fb is not None:
            return json.loads(fb)
        raise


def post_json(url: str, payload: dict, timeout: int = 12):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, OSError):
        fb = _curl_fallback(req, timeout)
        if fb is not None:
            return json.loads(fb)
        raise


def extract_cities(locs: list[str], city_map: list[tuple[re.Pattern, str]]) -> list[str]:
    found = set()
    for loc in locs:
        for pat, cname in city_map:
            if pat.search(loc):
                found.add(cname)
    return sorted(found)


def check_board(
    name: str,
    entry: dict,
    israel_re: re.Pattern,
    city_map: list[tuple[re.Pattern, str]],
) -> tuple[str, str, int, int, list[str]]:
    ats = entry.get("ats")
    if not isinstance(ats, dict) or not ats.get("ats") or not ats.get("id"):
        return name, "no-ats", 0, 0, []

    kind = ats["ats"].lower()
    cid = str(ats["id"])
    try:
        locs: list[str] = []
        total = 0
        if kind == "greenhouse":
            data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(cid)}/jobs")
            jobs = data.get("jobs", [])
            total = len(jobs)
            for j in jobs:
                loc = (j.get("location") or {}).get("name", "")
                if israel_re.search(loc):
                    locs.append(loc)
        elif kind == "lever":
            jobs = get_json(f"https://api.lever.co/v0/postings/{urllib.parse.quote(cid)}?mode=json")
            total = len(jobs)
            for j in jobs:
                cats = j.get("categories") or {}
                loc = cats.get("location", "") or ""
                all_locs = " ".join(cats.get("allLocations") or [])
                if israel_re.search(loc) or israel_re.search(all_locs):
                    locs.append(f"{loc} {all_locs}")
        elif kind == "ashby":
            data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(cid)}")
            jobs = data.get("jobs", [])
            total = len(jobs)
            for j in jobs:
                loc = j.get("location", "") or ""
                if israel_re.search(loc):
                    locs.append(loc)
        elif kind == "smartrecruiters":
            data = get_json(f"https://api.smartrecruiters.com/v1/companies/{urllib.parse.quote(cid)}/postings?limit=100")
            jobs = data.get("content", [])
            total = len(jobs)
            for j in jobs:
                loc_obj = j.get("location") or {}
                loc = f"{loc_obj.get('city', '')} {loc_obj.get('country', '')}"
                if (loc_obj.get("country") or "").lower() == "il" or israel_re.search(loc):
                    locs.append(loc)
        elif kind == "comeet":
            tok = ats.get("token", "")
            jobs = get_json(
                f"https://www.comeet.co/careers-api/2.0/company/{urllib.parse.quote(cid)}/positions"
                f"?token={urllib.parse.quote(tok)}"
            )
            total = len(jobs)
            for j in jobs:
                loc_obj = j.get("location") or {}
                loc = f"{loc_obj.get('name', '')} {loc_obj.get('city', '')} {loc_obj.get('country', '')}"
                if (loc_obj.get("country") or "").upper() in ("IL", "ISRAEL") or israel_re.search(loc):
                    locs.append(loc)
        elif kind == "workday":
            tenant = cid.split(".")[0]
            site = ats.get("token", "")
            facets: dict[str, list[str]] = {}
            if ats.get("facet") and "=" in ats["facet"]:
                fk, fv = ats["facet"].split("=", 1)
                facets[fk] = [x for x in fv.split("|") if x]
            data = post_json(
                f"https://{cid}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs",
                {"appliedFacets": facets, "limit": 20, "offset": 0, "searchText": "" if facets else "Israel"},
            )
            total = int(data.get("total") or 0)
            for j in data.get("jobPostings") or []:
                loc = j.get("locationsText") or ""
                if facets or israel_re.search(loc):
                    locs.append(loc)
            il_count = total if facets else len(locs)
            return name, "ok", total, il_count, extract_cities(locs, city_map)
        elif kind == "oracle":
            site = ats.get("token", "")
            facet = ats.get("facet", "")
            finder = f"findReqs;siteNumber={site},limit=25,offset=0"
            if facet:
                finder += f",selectedLocationsFacet={facet}"
            url = f"https://{cid}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations&finder={urllib.parse.quote(finder, safe=';=,')}"
            data = get_json(url)
            items = (data.get("items") or [{}])[0].get("requisitionList") or []
            total = len(items)
            for j in items:
                loc = j.get("PrimaryLocation") or ""
                if facet or israel_re.search(loc):
                    locs.append(loc)
        elif kind == "phenom":
            req = urllib.request.Request(f"https://{cid}/global/en/search-results?q=Israel", headers={"User-Agent": UA})
            try:
                with urllib.request.urlopen(req, timeout=12) as resp:
                    if resp.status == 200:
                        return name, "ok", 1, 1, []
            except (urllib.error.URLError, OSError):
                fb = _curl_fallback(req, 12)
                if fb and len(fb) > 200:
                    return name, "ok", 1, 1, []
                raise
            return name, "err:HTTPStatus", 0, 0, []
        else:
            return name, "unsupported", 0, 0, []
        return name, "ok", total, len(locs), extract_cities(locs, city_map)
    except Exception as exc:
        return name, f"err:{type(exc).__name__}", 0, 0, []


def main() -> None:
    ap = argparse.ArgumentParser(description="Verify live ATS boards in israel-companies.json")
    ap.add_argument("--in", dest="in_path", required=True, help="Input israel-companies.json")
    ap.add_argument("--out", dest="out_path", help="Output path (optional; updates cities if set)")
    ap.add_argument("--prune-dead", action="store_true", help="Drop boards that return HTTP/network errors")
    ap.add_argument("--require-israel-jobs", action="store_true", help="Drop boards with 0 open Israel jobs")
    ap.add_argument("--report", action="store_true", help="Print detailed breakdown of zero-Israel and error entries")
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    data = json.loads(Path(args.in_path).read_text(encoding="utf-8"))
    companies = {k: v for k, v in data.items() if k != "_note"}
    israel_re, city_map = load_city_matchers(companies)

    results: dict[str, tuple[str, int, int, list[str]]] = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(check_board, k, v, israel_re, city_map) for k, v in companies.items()]
        for fut in as_completed(futs):
            name, st, tot, il, cities = fut.result()
            results[name] = (st, tot, il, cities)

    ok_il = [k for k, (st, _, il, _) in results.items() if st == "ok" and il > 0]
    ok_zero = [k for k, (st, _, il, _) in results.items() if st == "ok" and il == 0]
    no_ats = [k for k, (st, _, _, _) in results.items() if st == "no-ats"]
    errs = [(k, results[k][0]) for k in results if results[k][0].startswith("err:")]

    print(
        f"Checked {len(companies)} entries: {len(ok_il)} live w/ Israel jobs, "
        f"{len(ok_zero)} live w/ 0 Israel jobs, {len(no_ats)} no-ats, {len(errs)} errors"
    )
    for k, err in sorted(errs):
        print(f"  ERROR {k}: {err}")
    if args.report and ok_zero:
        print(f"  0 Israel jobs ({len(ok_zero)}): {', '.join(sorted(ok_zero))}")

    if args.out_path:
        out = {"_note": data.get("_note", "")} if "_note" in data else {}
        for k, entry in companies.items():
            st, _, il, cities = results[k]
            if args.prune_dead and st.startswith("err:"):
                continue
            if args.require_israel_jobs and st == "ok" and il == 0:
                continue
            if cities:
                existing_cities = dict(entry.get("cities") or {})
                for c in cities:
                    existing_cities.setdefault(c, {})
                entry["cities"] = existing_cities
            out[k] = entry
        Path(args.out_path).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {len(out) - (1 if '_note' in out else 0)} companies to {args.out_path}")


if __name__ == "__main__":
    main()
