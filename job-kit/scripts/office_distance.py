#!/usr/bin/env python3
"""Find where an office is and how far it is from the nearest train station, with OpenStreetMap.
Standard library only.

    python office_distance.py --company "Cato Networks" --city "Tel Aviv" [--address "..."]
    python office_distance.py --prefilter DIR/prefilter.json --verdicts DIR/verdicts.json [--addresses DIR/addresses.json]

Batch mode handles the Apply and Maybe rows in the train tier (--tiers to change) and writes an
"office" entry into verdicts.json for each: the address found, the nearest heavy-rail station,
and the walking distance and time. addresses.json (optional) maps job ID to an office address
the model found on the company's own site; without one, the company name is searched in the
city, which finds big offices and misses small ones.

Services: Nominatim (geocoding), Overpass (stations) and the FOSSGIS foot router
(routing.openstreetmap.de). Their usage policies allow light personal use: one request a second,
an identifying User-Agent, results cached. Nothing about the user is sent, only company and city.
"""
import argparse, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request

UA = "job-kit-triage/1.0 (personal job search; office-to-station distance)"
NOMINATIM = "https://nominatim.openstreetmap.org"
OVERPASS = "https://overpass-api.de/api/interpreter,https://overpass.kumi.systems/api/interpreter"
ROUTER = "https://routing.openstreetmap.de/routed-foot"
_last = [0.0]


def get(url, data=None, timeout=30):
    wait = 1.1 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Language": "en,he"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    finally:
        _last[0] = time.time()


def geocode(base, q):
    url = f"{base}/search?" + urllib.parse.urlencode({"q": q, "format": "jsonv2", "limit": 1, "countrycodes": "il"})
    res = get(url)
    if not res:
        return None
    r = res[0]
    return {"lat": float(r["lat"]), "lon": float(r["lon"]), "found": r.get("display_name", "")}


def metres(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def stations(base, lat, lon, radius=4000):
    q = (f'[out:json][timeout:25];(node["railway"="station"](around:{radius},{lat},{lon});'
         f'node["railway"="halt"](around:{radius},{lat},{lon}););out tags center;')
    res, err = None, None
    for url in base.split(","):  # main server first, then a mirror
        try:
            res = get(url.strip(), urllib.parse.urlencode({"data": q}).encode(), timeout=60)
            break
        except (OSError, ValueError) as e:
            err = e
    if res is None:
        raise OSError(f"station lookup failed on every Overpass server: {err}")
    out = []
    for e in res.get("elements", []):
        t = e.get("tags", {})
        if t.get("station") in ("light_rail", "subway", "monorail", "funicular") or t.get("light_rail") == "yes":
            continue
        out.append({"name": t.get("name:en") or t.get("name", "station"), "lat": e["lat"], "lon": e["lon"]})
    return out


DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "israel-rail.md")


def data_stations(path=DATA):
    """Stations with coordinates from the generic data file ("Name @lat,lon"), if it has them."""
    if not os.path.exists(path):
        return []
    out = []
    for m in re.finditer(r"([^;:\n]+?)\s*@(-?\d+\.\d+),(-?\d+\.\d+)", open(path, encoding="utf-8").read()):
        out.append({"name": m.group(1).strip(), "lat": float(m.group(2)), "lon": float(m.group(3))})
    return out


def walk(base, a, b):
    url = f"{base}/route/v1/foot/{a[1]},{a[0]};{b[1]},{b[0]}?overview=false"
    try:
        r = get(url)
        if r.get("routes"):
            return round(r["routes"][0]["distance"]), round(r["routes"][0]["duration"] / 60), "walking route"
    except (OSError, ValueError, KeyError):
        pass
    d = metres(a, b) * 1.3
    return round(d), round(d / 80), "straight line x1.3 (router unavailable)"


def locate(a, company, city, address=None):
    q = address or f"{company}, {city}"
    try:
        g = geocode(a.nominatim, q)
        if not g and address:
            g = geocode(a.nominatim, f"{company}, {city}")
            q = f"{company}, {city}"
        if not g:
            return {"query": q, "status": "office not found on the map: check the company's site for the address"}
        here = (g["lat"], g["lon"])
        st = [s for s in data_stations() if metres(here, (s["lat"], s["lon"])) <= 4000]
        if not st:  # none with coordinates nearby (the data file may lack this city's stations): ask Overpass
            st = stations(a.overpass, g["lat"], g["lon"])
        info = {"query": q, "address": g["found"], "source": "address given" if address and q == address else "company name searched in city"}
        if not st:
            info["status"] = "no train station within 4 km"
            return info
        best = min(st, key=lambda s: metres((g["lat"], g["lon"]), (s["lat"], s["lon"])))
        d, mins, how = walk(a.router, (g["lat"], g["lon"]), (best["lat"], best["lon"]))
        info.update({"station": best["name"], "walk_m": d, "walk_min": mins, "method": how, "status": "ok"})
        return info
    except (OSError, ValueError, KeyError) as e:
        return {"query": q, "status": f"map lookup failed: {e}"}


def _place(s):
    return re.sub(r"[^a-z\u0590-\u05ff]+", "", (s or "").lower())


def load_policies(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k.lower(): v for k, v in data.items() if isinstance(v, dict)}


def policy_address_for(policies, company, city):
    entry = policies.get((company or "").lower())
    if not entry:
        return None
    cities = entry.get("cities") or {}
    cn = _place(city)
    for cname, cinfo in cities.items():
        if isinstance(cinfo, dict) and cinfo.get("address"):
            pn = _place(cname)
            if pn == cn or (cn and (cn.startswith(pn) or pn.startswith(cn))):
                return cinfo["address"]
    return entry.get("address")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--company")
    ap.add_argument("--city")
    ap.add_argument("--address")
    ap.add_argument("--prefilter")
    ap.add_argument("--verdicts")
    ap.add_argument("--addresses", help="JSON: job ID -> office address")
    ap.add_argument("--policies", help="optional company_policies.json (default: <jobs_folder>/company_policies.json)")
    ap.add_argument("--tiers", default="train", help="commute tiers to check, comma-separated")
    ap.add_argument("--nominatim", default=NOMINATIM, help=argparse.SUPPRESS)
    ap.add_argument("--overpass", default=OVERPASS, help=argparse.SUPPRESS)
    ap.add_argument("--router", default=ROUTER, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.company and a.city:
        print(json.dumps(locate(a, a.company, a.city, a.address), ensure_ascii=False, indent=1))
        return 0
    if not (a.prefilter and a.verdicts):
        sys.exit("give --company and --city, or --prefilter and --verdicts")
    rows = json.load(open(a.prefilter, encoding="utf-8"))["rows"]
    ver = json.load(open(a.verdicts, encoding="utf-8"))
    addr = json.load(open(a.addresses, encoding="utf-8")) if a.addresses and os.path.exists(a.addresses) else {}
    pol_path = a.policies or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(a.prefilter)))), "company_policies.json")
    policies = load_policies(pol_path)
    tiers = {t.strip() for t in a.tiers.split(",")}
    done, cache = 0, {}
    for r in rows:
        v = ver.get(r["id"], {})
        if v.get("verdict") not in ("Apply", "Apply-Pending", "Maybe") or r.get("commute") not in tiers:
            continue
        city = re.sub(r"\s+District$", "", r["location"].split(",")[0].strip())  # "Tel Aviv District" -> "Tel Aviv"
        explicit_addr = addr.get(r["id"]) or policy_address_for(policies, r["company"], city)
        ck = (r["company"].lower(), city.lower(), explicit_addr or "")
        if ck not in cache:
            cache[ck] = locate(a, r["company"], city, explicit_addr)
        v["office"] = cache[ck]
        ver[r["id"]] = v
        done += 1
        o = v["office"]
        print(f"{r['company']} ({city}): {o.get('station', '-')} {o.get('walk_m', '')}m {o.get('walk_min', '')}min [{o['status']}]")
        with open(a.verdicts, "w", encoding="utf-8") as f:
            json.dump(ver, f, ensure_ascii=False, indent=1)
    print(f"checked {done} postings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
