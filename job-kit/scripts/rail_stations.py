#!/usr/bin/env python3
"""One-time maintenance: add coordinates to the stations in data/israel-rail.md, with OpenStreetMap
Nominatim, so office_distance.py does not depend on a live station server. The coordinates are
generic (the same for every user): commit the updated data file with the skill.

    python rail_stations.py [--data ../data/israel-rail.md] [--force]

Each station line becomes "Name @lat,lon". Stations that already have coordinates are skipped
unless --force. One request a second; prints what it could not find so it can be fixed by hand.
"""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request

UA = "job-kit-triage/1.0 (station coordinates for a job-search skill)"


def find(name, city):
    for q in (f"{name} railway station, Israel", f"{name} train station", f"{city} railway station, Israel"):
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
            {"q": q, "format": "jsonv2", "limit": 5, "countrycodes": "il"})
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read().decode("utf-8"))
        time.sleep(1.1)
        for x in res:
            if x.get("category") == "railway" or x.get("type") in ("station", "halt") and "light" not in x.get("display_name", "").lower():
                return float(x["lat"]), float(x["lon"]), q
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "israel-rail.md"))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    lines = open(a.data, encoding="utf-8").read().split("\n")
    inside, missing = False, []
    for i, line in enumerate(lines):
        if line.startswith("## "):
            inside = line.lower().startswith("## stations")
            continue
        m = re.match(r"^- ([^:]+): (.+)$", line)
        if not (inside and m):
            continue
        city, out = m.group(1).strip(), []
        for st in [s.strip() for s in m.group(2).split(";")]:
            name = st.split("@")[0].strip()
            if "@" in st and not a.force:
                out.append(st)
                continue
            try:
                hit = find(name, city)
            except OSError as e:
                hit = None
                print(f"lookup failed for {name}: {e}", file=sys.stderr)
            if hit:
                out.append(f"{name} @{hit[0]:.5f},{hit[1]:.5f}")
                print(f"{name}: {hit[0]:.5f},{hit[1]:.5f}  ({hit[2]})")
            else:
                out.append(name)
                missing.append(name)
        lines[i] = f"- {city}: " + "; ".join(out)
        with open(a.data, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines))
    print(f"done; not found: {', '.join(missing) or 'none'}")


if __name__ == "__main__":
    sys.exit(main())
