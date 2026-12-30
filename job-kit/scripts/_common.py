#!/usr/bin/env python3
"""Shared internal helpers for job-kit scripts (standard library only)."""
import json
import os
import re
import shutil
import subprocess
import sys

MATCH_LEVELS = ("High", "Medium", "Low")


def check_match_levels(verdicts, path):
    """Stop on an unknown match level (a typo, or a file from before the rename) instead of misreading it."""
    for jid, v in verdicts.items():
        level = v.get("verdict") if isinstance(v, dict) else None
        if level and level not in MATCH_LEVELS:
            sys.exit(f"{path}: job {jid} has the match level {level!r}; use {', '.join(MATCH_LEVELS)}. "
                     "For results from an older version run migrate_match_names.py --jobs-folder <jobs folder> once.")
    return verdicts


def match_label(v):
    """What the user reads: a High match may still need its office days confirmed."""
    return "High \u00b7 check days" if v.get("verdict") == "High" and v.get("check_days") else v.get("verdict", "")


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
        line = re.sub(r"\s+#.*$", "", raw).rstrip()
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


def _read_json_dict(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k.lower(): v for k, v in data.items() if isinstance(v, dict)}


def _merge_company_entry(base, over):
    merged = {**base, **over}
    if isinstance(base.get("cities"), dict) or isinstance(over.get("cities"), dict):
        cities = {**(base.get("cities") or {})}
        for cname, cinfo in (over.get("cities") or {}).items():
            if isinstance(cinfo, dict) and isinstance(cities.get(cname), dict):
                cities[cname] = {**cities[cname], **cinfo}
            else:
                cities[cname] = cinfo
        merged["cities"] = cities
    return merged


def load_policies(path_or_jobs_folder):
    """Load merged company info: skill data/israel-companies.json + user companies.json (or company_policies.json)."""
    skill_data = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "israel-companies.json")
    out = _read_json_dict(skill_data)
    if not path_or_jobs_folder:
        return out
    p = str(path_or_jobs_folder)
    candidates = [os.path.join(p, "company_policies.json"), os.path.join(p, "companies.json")] if os.path.isdir(p) else [p]
    for cp in candidates:
        for k, v in _read_json_dict(cp).items():
            out[k] = _merge_company_entry(out[k], v) if k in out else v
    return out


def _city_entry(policies, company, city):
    """The company's entry and the office entry for a posting's city.

    The posting's city may be longer than the office name ("Tel Aviv-Yafo, Israel" for "Tel Aviv"):
    the longest office name it starts with wins, so "Haifa Bay" beats "Haifa". It may also be shorter
    ("Tel Aviv" for "Tel Aviv-Yafo"): that counts only when one office name fits, so a short name such
    as "Ramat" never guesses between two offices. No match gives (entry, None)."""
    entry = policies.get((company or "").lower())
    if not entry:
        return None, None
    cn = place(city)
    if not cn:
        return entry, None
    offices = [(place(n), info) for n, info in (entry.get("cities") or {}).items() if isinstance(info, dict)]
    within = [(pn, info) for pn, info in offices if pn and cn.startswith(pn)]
    if within:
        return entry, max(within, key=lambda o: len(o[0]))[1]
    wider = [info for pn, info in offices if pn.startswith(cn)]
    return entry, (wider[0] if len(wider) == 1 else None)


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


def skill_version(skill_dir=None):
    """Return the installed job-kit version tag (YY-MM-DD-<4hex>) or ''.

    Reads VERSION next to SKILL.md first (written by package_skill.py and
    update_skill.py for non-git installs), otherwise queries git for the last
    commit touching this skill folder.
    """
    base = os.path.realpath(skill_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    ver_file = os.path.join(base, "VERSION")
    if os.path.isfile(ver_file):
        try:
            with open(ver_file, encoding="utf-8") as f:
                first = f.readline().strip()
            if first:
                return first.split()[0]
        except OSError:
            pass
    try:
        r = subprocess.run(
            ["git", "-C", base, "log", "-1", "--date=format:%y-%m-%d", "--format=%cd-%H", "--", "."],
            capture_output=True, text=True, timeout=5,
        )
        out = r.stdout.strip()
        if r.returncode == 0 and "-" in out:
            date_part, sha = out.rsplit("-", 1)
            if re.fullmatch(r"\d{2}-\d{2}-\d{2}", date_part) and len(sha) >= 4:
                return f"{date_part}-{sha[:4].lower()}"
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def maybe_rebuild_index(jobs_folder):
    """Silently build or refresh <jobs_folder>/index.html, the hub. It is always
    created, so the hub is the one page the user opens; the other pages stay behind it."""
    if not jobs_folder or not os.path.isdir(jobs_folder):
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


def curl_fallback(req, timeout):
    """Send a urllib Request again through IPv4 curl, for when Windows Python's urllib hits ISP IPv6/TLS
    connection resets. Returns the body, or None when curl is missing or fails."""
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
