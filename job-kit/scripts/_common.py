#!/usr/bin/env python3
"""Shared internal helpers for job-kit scripts (standard library only)."""
import json
import os
import re
import sys


def refuse_inside_skill(path):
    """Personal data and results must live in the user's jobs folder, never in this (public) skill folder."""
    skill = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    p = os.path.realpath(str(path))
    if (p == skill or p.startswith(skill + os.sep)) and not p.startswith(os.path.join(skill, "private") + os.sep):
        sys.exit(f"refusing to write inside the skill folder ({p}); use your jobs folder or a 'private/' folder")


def parse_config(text):
    """Parse top-level scalar/list keys from job-kit.config.md."""
    cfg, key = {}, None
    for raw in text.splitlines():
        line = raw.split("  #")[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if m and not line.startswith(" "):
            key, val = m.group(1), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                cfg[key] = [v.strip().strip("\"'") for v in val[1:-1].split(",") if v.strip()]
            elif val in ("|", ""):
                cfg[key] = [] if val == "" else ""
            else:
                cfg[key] = val.strip("\"'")
        elif key and line.lstrip().startswith("- "):
            if not isinstance(cfg.get(key), list):
                cfg[key] = []
            cfg[key].append(line.lstrip()[2:].strip().strip("\"'"))
    return cfg


def place(s):
    """Lower-case a place name and strip punctuation for fuzzy city matching."""
    return re.sub(r"[^a-z\u0590-\u05ff]+", "", (s or "").lower())


def load_policies(path_or_jobs_folder):
    """Load company_policies.json from a file path or jobs folder."""
    if not path_or_jobs_folder:
        return {}
    p = str(path_or_jobs_folder)
    if os.path.isdir(p):
        p = os.path.join(p, "company_policies.json")
    if not os.path.isfile(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k.lower(): v for k, v in data.items() if isinstance(v, dict)}


def _city_entry(policies, company, city):
    entry = policies.get((company or "").lower())
    if not entry:
        return None, None
    cities = entry.get("cities") or {}
    cn = place(city)
    for cname, cinfo in cities.items():
        if isinstance(cinfo, dict):
            pn = place(cname)
            if pn == cn or (cn and (cn.startswith(pn) or pn.startswith(cn))):
                return entry, cinfo
    return entry, None


def policy_mode_for(policies, company, city):
    entry, cinfo = _city_entry(policies, company, city)
    if cinfo and cinfo.get("mode"):
        return cinfo["mode"]
    return entry.get("default_mode", "") if entry else ""


def policy_address_for(policies, company, city):
    entry, cinfo = _city_entry(policies, company, city)
    if cinfo and cinfo.get("address"):
        return cinfo["address"]
    return entry.get("address") if entry else None


def maybe_rebuild_index(jobs_folder):
    """Silently refresh <jobs_folder>/index.html if it already exists."""
    if not jobs_folder or not os.path.isfile(os.path.join(jobs_folder, "index.html")):
        return
    try:
        import build_index
        argv_bak = sys.argv
        sys.argv = ["build_index", "--jobs-folder", str(jobs_folder)]
        try:
            build_index.main()
        finally:
            sys.argv = argv_bak
    except (OSError, SystemExit, ValueError):
        pass
