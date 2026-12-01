#!/usr/bin/env python3
"""Import a LinkedIn data export (.zip or folder) for job-kit Setup & Profile Audit.

1. Reads Company Follows.csv and optionally probes public Greenhouse/Lever/Ashby
   job-board APIs (--detect-ats) for companies not yet in job-kit.config.md.
2. Compares Profile.csv, Positions.csv, Skills.csv and Education.csv against
   the user's Master resume (--master) to surface profile gaps or stale titles.

Standard library only.

Usage:
    python import_linkedin.py --export LinkedInExport.zip [--config job-kit.config.md]
        [--master "Resume - Master.md"] [--detect-ats] [--out linkedin-audit.md]
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import refuse_inside_skill


def read_csv_rows(export_path, filename):
    """Read rows from a CSV file inside a .zip export or extracted directory."""
    text = None
    if os.path.isfile(export_path) and export_path.lower().endswith(".zip"):
        with zipfile.ZipFile(export_path) as z:
            matches = [n for n in z.namelist() if os.path.basename(n).lower() == filename.lower()]
            if matches:
                text = z.read(matches[0]).decode("utf-8-sig", "replace")
    elif os.path.isdir(export_path):
        for root, _, files in os.walk(export_path):
            for f in files:
                if f.lower() == filename.lower():
                    text = open(os.path.join(root, f), encoding="utf-8-sig", errors="replace").read()
                    break
            if text is not None:
                break
    if not text:
        return []
    return list(csv.DictReader(io.StringIO(text)))


def read_connections(export_path):
    """Read Connections.csv (skipping LinkedIn's preamble lines before 'First Name,')."""
    text = None
    if os.path.isfile(export_path) and export_path.lower().endswith(".zip"):
        with zipfile.ZipFile(export_path) as z:
            matches = [n for n in z.namelist() if os.path.basename(n).lower() == "connections.csv"]
            if matches:
                text = z.read(matches[0]).decode("utf-8-sig", "replace")
    elif os.path.isdir(export_path):
        for root, _, files in os.walk(export_path):
            for f in files:
                if f.lower() == "connections.csv":
                    text = open(os.path.join(root, f), encoding="utf-8-sig", errors="replace").read()
                    break
            if text is not None:
                break
    if not text:
        return []
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith("First Name,")), 0)
    return list(csv.DictReader(lines[start:]))


def _conn_priority(pos):
    pl = (pos or "").lower()
    if any(k in pl for k in ("vp ", "vice president", "cto", "head of", "director", "chief of staff")):
        return 0
    if any(k in pl for k in ("recruit", "talent", "hr ", "human resources")):
        return 1
    if any(k in pl for k in ("manager", "team lead", "tech lead", "lead")):
        return 2
    if any(k in pl for k in ("architect", "principal", "distinguished", "staff", "fellow")):
        return 3
    return 4


def build_connections_index(connections):
    """Group 1st-degree connections by normalized company name, sorted by outreach leverage."""
    by_company = defaultdict(list)
    for r in connections:
        comp = (r.get("Company") or "").strip()
        if not comp:
            continue
        key = slugify(comp)
        if not key:
            continue
        name = ((r.get("First Name") or "") + " " + (r.get("Last Name") or "")).strip()
        pos = (r.get("Position") or "").strip()
        url = (r.get("URL") or "").strip()
        by_company[key].append({
            "name": name,
            "role": pos,
            "company": comp,
            "url": url,
            "priority": _conn_priority(pos),
        })
    for key in by_company:
        by_company[key].sort(key=lambda x: (x["priority"], x["name"].lower()))
    return {"total": len(connections), "by_company": dict(by_company)}


def configured_companies(config_path):
    if not config_path or not os.path.isfile(config_path):
        return set()
    try:
        import fetch_careers
        return {c["name"].lower() for c in fetch_careers.load_companies(config_path) if c.get("name")}
    except Exception:
        return set()


def slugify(name):
    s = re.sub(r"\b(inc|ltd|corp|corporation|technologies|technology|networks|labs|group|co)\b", "", name, flags=re.I)
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def probe_ats(company_name):
    """Probe public Greenhouse, Lever, and Ashby endpoints for a company slug."""
    slug = slugify(company_name)
    full_slug = re.sub(r"[^a-z0-9]+", "", company_name.lower())
    slugs = list(dict.fromkeys(s for s in (full_slug, slug) if len(s) >= 2))
    endpoints = [
        ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/{}/jobs"),
        ("lever", "https://api.lever.co/v0/postings/{}"),
        ("ashby", "https://api.ashbyhq.com/posting-api/job-board/{}"),
    ]
    for s in slugs:
        for ats, tmpl in endpoints:
            url = tmpl.format(s)
            req = urllib.request.Request(url, headers={"User-Agent": "job-kit-import/1.0", "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    if r.status == 200:
                        return ats, s
            except (urllib.error.URLError, OSError):
                continue
    return None, None


def master_skills_and_text(master_path):
    if not master_path or not os.path.isfile(master_path):
        return "", set()
    txt = open(master_path, encoding="utf-8", errors="replace").read()
    body = txt.split("Private Working Notes")[0]
    tokens = {t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{1,}", body)}
    return body, tokens


def build_report(export_path, config_path, master_path, do_detect):
    follows = read_csv_rows(export_path, "Company Follows.csv")
    follow_names = [r.get("Organization") or r.get("Company Name") or next(iter(r.values()), "") for r in follows]
    follow_names = [n.strip() for n in follow_names if n and n.strip()]
    known = configured_companies(config_path)
    unconfigured = [n for n in follow_names if n.lower() not in known]

    detected = []
    if do_detect and unconfigured:
        for name in unconfigured:
            ats, cid = probe_ats(name)
            if ats:
                detected.append((name, ats, cid))

    profile = read_csv_rows(export_path, "Profile.csv")
    positions = read_csv_rows(export_path, "Positions.csv")
    skills = read_csv_rows(export_path, "Skills.csv")
    education = read_csv_rows(export_path, "Education.csv")
    connections = read_connections(export_path)
    conn_index = build_connections_index(connections) if connections else None

    li_skills = [r.get("Name", "").strip() for r in skills if r.get("Name", "").strip()]
    master_body, master_tokens = master_skills_and_text(master_path)

    lines = ["# LinkedIn Export Import & Profile Audit", ""]
    lines.append(f"- **Followed companies:** {len(follow_names)} ({len(unconfigured)} not yet in `companies:` config)")
    if conn_index:
        matched_known = {k: len(conn_index["by_company"].get(slugify(k), [])) for k in known}
        matched_known = {k: v for k, v in matched_known.items() if v > 0}
        lines.append(f"- **1st-degree connections:** {conn_index['total']} across {len(conn_index['by_company'])} companies"
                     + (f" ({len(matched_known)} configured target companies matched)" if matched_known else ""))
    if detected:
        lines.append(f"- **Public ATS detected:** {len(detected)} new candidates")
        lines.append("")
        lines.append("## Suggested `companies:` entries")
        lines.append("```yaml")
        for name, ats, cid in detected:
            lines.append(f"  - name: {name}\n    ats: {ats}\n    id: {cid}")
        lines.append("```")
    elif unconfigured:
        lines.append("- Run with `--detect-ats` to probe public Greenhouse/Lever/Ashby boards for followed companies.")

    lines.append("")
    lines.append("## Profile Audit (LinkedIn Export vs Master)")
    if profile:
        p = profile[0]
        headline = p.get("Headline", "").strip()
        summary = p.get("Summary", "").strip()
        lines.append(f"- **Headline:** {headline or '(empty)'}")
        lines.append(f"- **Summary length:** {len(summary)} chars")
    if positions:
        lines.append(f"- **Positions ({len(positions)}):**")
        for pos in positions:
            t = pos.get("Title", "").strip()
            c = pos.get("Company Name", "").strip()
            s = pos.get("Started On", "").strip()
            e = pos.get("Finished On", "").strip() or "Present"
            lines.append(f"  - {t} @ {c} ({s} - {e})")
    if education:
        lines.append(f"- **Education ({len(education)}):**")
        for ed in education:
            lines.append(f"  - {ed.get('Degree Name', '').strip()} — {ed.get('School Name', '').strip()} ({ed.get('Start Date', '').strip()}-{ed.get('End Date', '').strip()})")
    if li_skills:
        missing_in_master = [s for s in li_skills if s.lower() not in master_tokens] if master_tokens else []
        lines.append(f"- **LinkedIn Skills ({len(li_skills)}):** {', '.join(li_skills[:25])}" + (" ..." if len(li_skills) > 25 else ""))
        if missing_in_master:
            lines.append(f"- **Skills on LinkedIn not found verbatim in Master:** {', '.join(missing_in_master)}")
    if master_body:
        # Highlight key Master headline terms missing from LinkedIn headline/positions
        li_blob = " ".join([
            (profile[0].get("Headline", "") + " " + profile[0].get("Summary", "")) if profile else "",
            " ".join(p.get("Title", "") + " " + p.get("Description", "") for p in positions),
            " ".join(li_skills),
        ]).lower()
        key_terms = [t for t in ("Staff", "SAI", "SONiC", "PTP", "ERSPAN", "ACL", "C++", "PyTorch") if t.lower() in master_body.lower() and t.lower() not in li_blob]
        if key_terms:
            lines.append(f"- **Master terms missing from LinkedIn export:** {', '.join(key_terms)}")

    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", required=True, help="path to LinkedIn data export .zip or folder")
    ap.add_argument("--config", help="job-kit.config.md")
    ap.add_argument("--master", help="Resume - Master.md")
    ap.add_argument("--detect-ats", action="store_true", help="probe public ATS boards for followed companies")
    ap.add_argument("--connections-out", help="optional JSON output path for 1st-degree connections index (e.g. <jobs>/connections.json)")
    ap.add_argument("--out", help="optional output Markdown file path")
    a = ap.parse_args()

    if a.connections_out:
        refuse_inside_skill(a.connections_out)
        conns = read_connections(a.export)
        idx = build_connections_index(conns)
        os.makedirs(os.path.dirname(os.path.abspath(a.connections_out)) or ".", exist_ok=True)
        with open(a.connections_out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(idx, f, ensure_ascii=False, indent=2)
        print(f"wrote {a.connections_out} ({idx['total']} connections)")

    report = build_report(a.export, a.config, a.master, a.detect_ats)
    if a.out:
        refuse_inside_skill(a.out)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"wrote {a.out}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
