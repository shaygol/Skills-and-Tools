#!/usr/bin/env python3
"""List the cities reachable from a home city by a direct train (no change), from the generic
data/israel-rail.md. Run once at setup; the model then asks the user which of these are
acceptable (or checks travel times) and saves them as `train_cities` in the config.

    python rail_reach.py --home "Haifa" [--data ../data/israel-rail.md] [--exclude "Kiryat Motzkin,Nesher"]
"""
import argparse, os, re, sys


def place(s):
    return re.sub(r"[^a-z֐-׿]+", "", (s or "").lower())


def load(path):
    text = open(path, encoding="utf-8").read()
    lines = {}
    sec = re.search(r"^## Lines.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    for raw in (sec.group(1) if sec else "").splitlines():
        m = re.match(r"^\s*-\s*([^:]+):\s*(.+)$", raw)
        if m:
            lines[m.group(1).strip()] = [c.strip() for c in m.group(2).split(">") if c.strip()]
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--home", required=True)
    ap.add_argument("--data", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "israel-rail.md"))
    ap.add_argument("--exclude", default="", help="comma-separated cities to leave out (for example nearby_cities)")
    a = ap.parse_args()
    lines = load(a.data)
    home, skip = place(a.home), {place(c) for c in a.exclude.split(",") if c.strip()}
    reach = {}
    for name, cities in lines.items():
        keys = [place(c) for c in cities]
        if home not in keys:
            continue
        i = keys.index(home)
        for j, c in enumerate(cities):
            if j != i and place(c) not in skip:
                stops = abs(j - i)
                cur = reach.get(c)
                if not cur or stops < cur[0]:
                    reach[c] = (stops, name)
    if not reach:
        sys.exit(f"no line in {a.data} passes through {a.home}; check the spelling or the data file")
    for c, (stops, name) in sorted(reach.items(), key=lambda x: x[1][0]):
        print(f"{c}: {stops} {'city' if stops == 1 else 'cities'} away, {name}")


if __name__ == "__main__":
    sys.exit(main())
