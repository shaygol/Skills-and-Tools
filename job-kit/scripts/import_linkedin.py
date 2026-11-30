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
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile


def refuse_inside_skill(path):
    skill = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    p = os.path.realpath(path)
    if (p == skill or p.startswith(skill + os.sep)) and not p.startswith(os.path.join(skill, "private") + os.sep):
        sys.exit(f"refusing to write inside the skill folder ({p}); use your jobs folder or a 'private/' folder")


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


def configured_companies(config_path):
    if not config_path or not os.path.isfile(config_path):
        return set()
    text = open(config_path, encoding="utf-8", errors="replace").read()
    names = set()
    in_comp = False
    for raw in text.splitlines():
        line = raw.split("  #")[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^companies:\s*$", line):
            in_comp = True
            continue
        if in_comp and not line.startswith(" "):
            in_comp = False
        if in_comp:
            m = re.match(r"^\s*-\s*name:\s*(.+)$", line)
            if m:
                names.add(m.group(1).strip().strip("\"'").lower())
    return names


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

    li_skills = [r.get("Name", "").strip() for r in skills if r.get("Name", "").strip()]
    master_body, master_tokens = master_skills_and_text(master_path)

    lines = ["# LinkedIn Export Import & Profile Audit", ""]
    lines.append(f"- **Followed companies:** {len(follow_names)} ({len(unconfigured)} not yet in `companies:` config)")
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
    ap.add_argument("--out", help="optional output Markdown file path")
    a = ap.parse_args()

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
