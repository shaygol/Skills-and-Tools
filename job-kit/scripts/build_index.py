#!/usr/bin/env python3
"""Scan a user's jobs folder and generate a unified, single-tab index.html hub.

Supports switching between Triage Shortlists, Applications, Markdown Reports,
Interview Prep pages (Prep/ for shared material, company folders for the rest),
Resumes (PDF/Markdown), LinkedIn Audit, and Config inside the same tab.

Usage:
    python build_index.py --jobs-folder DIR [--config job-kit.config.md] [--out DIR/index.html]
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import parse_config, refuse_inside_skill, skill_version


def parse_config_paths(config_path: Path | None) -> dict[str, str]:
    if not config_path or not config_path.is_file():
        return {}
    cfg = parse_config(config_path.read_text(encoding="utf-8", errors="replace"))
    return {k: str(cfg[k]) for k in ("master", "general_resume") if cfg.get(k)}


def read_text_safe(path: Path, limit: int | None = None) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        return text[:limit] if limit is not None else text
    except OSError:
        return ""


def _run_sort_key(p: Path) -> tuple[str, str]:
    m = re.search(r"(\d{4}-\d{2}-\d{2})$", p.name)
    return (m.group(1) if m else "", p.name)


def _norm_row_key(r: dict) -> tuple[str, str, str]:
    n = lambda s: re.sub(r"[^a-z0-9\u0590-\u05ff]+", " ", (s or "").lower()).strip()
    return (n(r.get("company", "")), n(r.get("title", "")), n(r.get("location", "")))


def build_combined_run(root: Path, runs: list[dict]) -> dict | None:
    """Merge all Triage runs (newest first, deduplicated by job ID and company/title/location) into Triage/_all/shortlist.html."""
    if len(runs) < 2:
        return None
    triage_dir = root / "Triage"
    combined_dir = triage_dir / "_all"
    combined_dir.mkdir(parents=True, exist_ok=True)
    merged_rows: dict[str, dict] = {}
    seen_keys: dict[tuple[str, str, str], str] = {}
    merged_ver: dict[str, dict] = {}
    total_read = 0
    total_reposts = 0
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import postings_io
    merged_posts: dict[str, dict] = {}
    for run in runs:  # runs is already sorted newest-first
        sub = triage_dir / run["name"]
        pf_path = sub / "prefilter.json"
        ver_path = sub / "verdicts.json"
        pdir = sub / "postings"
        if pdir.is_dir():
            for p in postings_io.load(str(pdir)):
                if p.get("id") and p["id"] not in merged_posts:
                    merged_posts[p["id"]] = p
        if not pf_path.exists():
            continue
        try:
            pf = json.loads(pf_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        total_read += pf.get("read", 0)
        total_reposts += pf.get("reposts_merged", 0)
        ver = {}
        if ver_path.exists():
            try:
                ver = json.loads(ver_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                ver = {}
        for r in pf.get("rows", []):
            jid = r.get("id", "")
            if not jid:
                continue
            nk = _norm_row_key(r)
            if jid not in merged_rows and nk in seen_keys:
                continue
            # Prefer real verdicts over seen-skip when merging across runs
            if jid not in merged_rows:
                merged_rows[jid] = r
                if nk[1]:
                    seen_keys[nk] = jid
            elif merged_rows[jid].get("status") == "seen-skip" and r.get("status") != "seen-skip":
                merged_rows[jid] = r
            if jid in ver and jid not in merged_ver:
                merged_ver[jid] = ver[jid]

    pf_out = combined_dir / "prefilter.json"
    ver_out = combined_dir / "verdicts.json"
    sl_out = combined_dir / "shortlist.html"
    p_out_dir = combined_dir / "postings"
    p_out_dir.mkdir(parents=True, exist_ok=True)
    with (p_out_dir / "postings.jsonl").open("w", encoding="utf-8", newline="\n") as pf_jl:
        for p in merged_posts.values():
            pf_jl.write(json.dumps(p, ensure_ascii=False) + "\n")
    pf_out.write_text(json.dumps({"read": total_read, "reposts_merged": total_reposts, "rows": list(merged_rows.values())}, indent=2), encoding="utf-8")
    ver_out.write_text(json.dumps(merged_ver, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build combined shortlist.html using build_results_page.py from the same skill scripts/
    import build_results_page
    argv_bak = sys.argv
    sys.argv = [
        "build_results_page",
        "--prefilter", str(pf_out),
        "--verdicts", str(ver_out),
        "--out", str(sl_out),
        "--title", "All Triage Runs (Combined)",
    ]
    apps = root / "Applications" / "applications.json"
    if apps.is_file():
        sys.argv += ["--applications", str(apps), "--jobs-folder", str(root)]
    try:
        build_results_page.main()
    finally:
        sys.argv = argv_bak

    counts = {"Apply": 0, "Apply-Pending": 0, "Maybe": 0, "Skip": 0, "seen_skip": 0}
    for r in merged_rows.values():
        v = (merged_ver.get(r.get("id", "")) or {}).get("verdict")
        if v in counts:
            counts[v] += 1
        elif r.get("status") == "seen-skip":
            counts["seen_skip"] += 1

    return {
        "name": "All Runs (Combined)",
        "shortlist": sl_out.relative_to(root).as_posix(),
        "report_rel": "",
        "report_md": "",
        "counts": counts,
    }


def gather_triage_runs(root: Path) -> list[dict]:
    triage_dir = root / "Triage"
    if not triage_dir.exists():
        return []
    runs = []
    for sub in sorted(triage_dir.iterdir(), key=_run_sort_key, reverse=True):
        if sub.name.startswith("_") or not sub.is_dir():
            continue
        shortlist = sub / "shortlist.html"
        if not shortlist.exists():
            continue
        report = triage_dir / f"Triage - {sub.name}.md"
        if not report.exists():
            m = re.search(r"(\d{4}-\d{2}-\d{2})$", sub.name)
            if m:
                cands = list(triage_dir.glob(f"Triage - *{m.group(1)}*.md"))
                if cands:
                    report = cands[0]

        counts = {"Apply": 0, "Apply-Pending": 0, "Maybe": 0, "Skip": 0, "seen_skip": 0}
        pf_path = sub / "prefilter.json"
        ver_path = sub / "verdicts.json"
        pf_rows = []
        if pf_path.exists():
            try:
                pf_rows = json.loads(pf_path.read_text(encoding="utf-8")).get("rows", [])
            except (OSError, ValueError):
                pf_rows = []
        ver = {}
        if ver_path.exists():
            try:
                ver = json.loads(ver_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                ver = {}
        for r in pf_rows:
            v = (ver.get(r.get("id", "")) or {}).get("verdict")
            if v in counts:
                counts[v] += 1
            elif r.get("status") == "seen-skip":
                counts["seen_skip"] += 1

        runs.append({
            "name": sub.name,
            "shortlist": shortlist.relative_to(root).as_posix(),
            "report_rel": report.relative_to(root).as_posix() if report.exists() else "",
            "report_md": read_text_safe(report) if report.exists() else "",
            "counts": counts,
        })
    combined = build_combined_run(root, runs)
    if combined:
        runs.insert(0, combined)
    return runs


CLOSED_STATUSES = {"accepted", "rejected", "withdrawn", "no-response"}
ACTIVE_STATUS_RANK = {"offer": 0, "interview": 1, "screening": 2, "applied": 3, "ready": 4, "outreach": 5}


def _load_applications(root: Path) -> list[dict]:
    app_json = root / "Applications" / "applications.json"
    if not app_json.exists():
        return []
    try:
        return json.loads(app_json.read_text(encoding="utf-8")).get("applications", [])
    except (OSError, ValueError):
        return []


def _norm_company(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def _match_company_meta(folder_name: str, apps: list[dict]) -> dict:
    key = _norm_company(folder_name)
    if not key or not apps:
        return {"section": "active", "status": "", "next_date": ""}
    exact = [a for a in apps if _norm_company(str(a.get("company", ""))) == key]
    hits = exact or [
        a for a in apps
        if len(key) >= 3 and len(_norm_company(str(a.get("company", "")))) >= 3
        and (_norm_company(str(a.get("company", ""))).startswith(key) or key.startswith(_norm_company(str(a.get("company", "")))))
    ]
    if not hits:
        return {"section": "active", "status": "", "next_date": ""}
    active = [a for a in hits if a.get("status") not in CLOSED_STATUSES]
    if not active:
        return {"section": "archived", "status": str(hits[-1].get("status", "")), "next_date": ""}
    active.sort(key=lambda a: (ACTIVE_STATUS_RANK.get(a.get("status", ""), 9), (a.get("next") or {}).get("date") or "9999-99-99"))
    top = active[0]
    return {
        "section": "active",
        "status": str(top.get("status", "")),
        "next_date": str((top.get("next") or {}).get("date") or ""),
    }


def _short_prep_label(group: str, label: str, stem: str) -> str:
    s = label.replace("_", " ").strip() if label == stem else label.strip()
    if group == "Shared":
        if ":" in s and len(s) > 32:
            head = s.split(":", 1)[0].strip()
            if head:
                return head
        return s
    # Drop redundant leading company name (e.g. "Acme JR100001 — ...", "Globex Data — ...")
    g_re = re.escape(group)
    s = re.sub(rf"^{g_re}(?:\s+\w+)?\s*[—–\-:]\s*", "", s, count=1, flags=re.IGNORECASE)
    s = re.sub(rf"^{g_re}\s+", "", s, count=1, flags=re.IGNORECASE)
    # Collapse common Hebrew "הכנה ל-<Company>..." prefixes before trailing-company strip
    s = re.sub(rf"^הכנה\s+ל[־\-]?{g_re}\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(rf"\s*[—–\-:]\s*{g_re}$", "", s, count=1, flags=re.IGNORECASE)
    s = s.strip(" —–-:")
    return s or group


def gather_applications(root: Path) -> dict | None:
    app_html = root / "Applications" / "applications.html"
    app_json = root / "Applications" / "applications.json"
    if not app_html.exists() and not app_json.exists():
        return None
    apps = _load_applications(root)
    active = sum(1 for a in apps if a.get("status") not in CLOSED_STATUSES)
    return {
        "html": app_html.relative_to(root).as_posix() if app_html.exists() else "",
        "active": active,
        "total": len(apps),
    }


PREP_NAME = re.compile(r"prep|company[ _-]?profile|interview[ _-]?plan", re.IGNORECASE)
PREP_NOT_COMPANY = {"prep", "triage", "applications", "backup", "templates", "resume"}


def _prep_item(root: Path, path: Path, group: str, meta: dict | None = None) -> dict:
    kind = "md" if path.suffix.lower() == ".md" else "page"
    text = read_text_safe(path)
    pattern = r"^#\s+(.+)$" if kind == "md" else r"<title>([^<]+)</title>"
    found = re.search(pattern, text, re.MULTILINE | re.IGNORECASE)
    label = html.unescape(found.group(1)).strip() if found else path.stem
    m = meta or {"section": "shared" if group == "Shared" else "active", "status": "", "next_date": ""}
    item = {
        "group": group,
        "label": label,
        "short_label": _short_prep_label(group, label, path.stem),
        "section": m["section"],
        "status": m["status"],
        "next_date": m["next_date"],
        "kind": kind,
        "rel": path.relative_to(root).as_posix(),
    }
    if kind == "md":
        item["text"] = text
    return item


def gather_prep(root: Path) -> list[dict]:
    """Prep material: everything under Prep/ (shared), then prep-named files in company folders."""
    suffixes = {".html", ".md"}
    apps = _load_applications(root)
    shared = root / "Prep"
    items = [_prep_item(root, p, "Shared", {"section": "shared", "status": "", "next_date": ""})
             for p in sorted(shared.rglob("*"), key=lambda q: q.as_posix().lower())
             if p.is_file() and p.suffix.lower() in suffixes] if shared.is_dir() else []
    for folder in sorted(root.iterdir(), key=lambda q: q.name.lower()):
        if not folder.is_dir() or folder.name.startswith((".", "_")) or folder.name.lower() in PREP_NOT_COMPANY:
            continue
        meta = _match_company_meta(folder.name, apps)
        for p in sorted(folder.iterdir(), key=lambda q: q.name.lower()):
            if (p.is_file() and p.suffix.lower() in suffixes and PREP_NAME.search(p.stem)
                    and not p.name.startswith(("Handoff", "Resume", "Cover Letter"))):
                items.append(_prep_item(root, p, folder.name, meta))
    return items


def gather_docs(root: Path, config_path: Path | None) -> list[dict]:
    cfg = parse_config_paths(config_path)
    docs = []
    if cfg.get("general_resume") and (root / cfg["general_resume"]).is_file():
        p = root / cfg["general_resume"]
        docs.append({"id": "resume-pdf", "label": "General Resume (PDF)", "kind": "pdf", "rel": p.relative_to(root).as_posix()})
    if cfg.get("master") and (root / cfg["master"]).is_file():
        p = root / cfg["master"]
        docs.append({"id": "master-md", "label": "Master Resume", "kind": "md", "rel": p.relative_to(root).as_posix(), "text": read_text_safe(p)})
    audits = sorted((root / "resume").glob("LinkedIn Audit*.md"), reverse=True) if (root / "resume").is_dir() else []
    if audits:
        p = audits[0]
        docs.append({"id": "linkedin-audit", "label": "LinkedIn Audit", "kind": "md", "rel": p.relative_to(root).as_posix(), "text": read_text_safe(p)})
    if config_path and config_path.is_file():
        docs.append({"id": "config-md", "label": "Config", "kind": "code", "rel": config_path.relative_to(root).as_posix(), "text": read_text_safe(config_path)})
    return docs


def gather_workspace(root: Path, config_path: Path | None) -> dict:
    return {
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "version": skill_version(),
        "triage_runs": gather_triage_runs(root),
        "applications": gather_applications(root),
        "prep": gather_prep(root),
        "docs": gather_docs(root, config_path),
    }


HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Job Dashboard</title>
<style>
:root{
  --bg:#f6f8fa;--card:#ffffff;--fg:#1f2328;--mut:#59636e;--line:#d0d7de;
  --acc:#0969da;--acc-bg:#ddf4ff;--tag-bg:#eff1f3;--soft:#e4eeff;
  --apply:#1a7f37;--maybe:#7f5200;--ok:var(--apply);
  color-scheme:light;
}
@media(prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --bg:#0d1117;--card:#161b22;--fg:#e6edf3;--mut:#9aa4b8;--line:#30363d;
    --acc:#58a6ff;--acc-bg:#1f6feb26;--tag-bg:#21262d;--soft:#1f2d47;
    --apply:#3fb950;--maybe:#d29922;
    color-scheme:dark;
  }
}
:root[data-theme="dark"]{
  --bg:#0d1117;--card:#161b22;--fg:#e6edf3;--mut:#9aa4b8;--line:#30363d;
  --acc:#58a6ff;--acc-bg:#1f6feb26;--tag-bg:#21262d;--soft:#1f2d47;
  --apply:#3fb950;--maybe:#d29922;
  color-scheme:dark;
}
*{box-sizing:border-box}
html,body{height:100%;margin:0;font:14px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg);scrollbar-color:var(--line) transparent;accent-color:var(--acc)}
::selection{background:color-mix(in srgb,var(--acc) 28%,transparent);color:var(--fg)}
body{display:flex;flex-direction:column}
header{background-color:var(--card);background-image:linear-gradient(110deg,var(--card) 15%,var(--soft));border-bottom:1px solid var(--line);padding:8px 16px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}
.left,.right,.seg{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
h1{margin:0 4px 0 0;font-size:16px;font-weight:700;letter-spacing:-.015em}
.ver{font-size:11.5px;font-family:ui-monospace,Consolas,monospace;color:var(--mut);background:var(--tag-bg);padding:1px 7px;border-radius:10px;border:1px solid var(--line)}
[hidden]{display:none!important}
#liveBadge{flex:none;width:8px;height:8px;border-radius:50%;background:var(--ok)}
.seg{background:var(--bg);padding:3px;border-radius:8px;border:1px solid var(--line);gap:2px}
.seg button{border:none;background:transparent;padding:4px 10px;border-radius:6px;font-size:13px;color:var(--mut);cursor:pointer;font-weight:500;transition:color .12s ease,background .12s ease}
.seg button:hover{color:var(--fg)}
.seg button.active{background:var(--card);color:var(--fg);font-weight:600;box-shadow:0 1px 2px rgba(0,0,0,.08)}
.cnt{font-size:11px;font-variant-numeric:tabular-nums;background:var(--tag-bg);color:var(--fg);padding:0 6px;border-radius:9px;margin-left:4px;opacity:.85}
button.ctl,a.ctl,select.ctl{padding:4px 10px;min-height:30px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg);font:inherit;font-size:12.5px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px;transition:border-color .12s ease,color .12s ease}
button.ctl:hover,a.ctl:hover,select.ctl:hover{border-color:var(--acc);color:var(--acc)}
button:focus-visible,a:focus-visible,select:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
.subbar{background:var(--bg);border-bottom:1px solid var(--line);padding:6px 16px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px}
.subbar button.ctl.active{border-color:var(--acc);color:var(--acc);font-weight:600}
.subbar button.ctl.archived{border-style:dashed;color:var(--mut)}
.subbar button.ctl.archived.active{color:var(--acc);border-color:var(--acc)}
.pgrp{display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap}
.plbl{font-size:11.5px;font-weight:600;color:var(--mut);text-transform:uppercase;letter-spacing:.03em;margin-right:2px}
.psep{width:1px;height:18px;background:var(--line);margin:0 4px}
.pdt{font-size:11px;font-variant-numeric:tabular-nums;color:var(--mut);margin-left:3px}
.prep-sel{display:none;width:100%}
.pills{display:flex;gap:6px;align-items:center;color:var(--mut)}
.pill{padding:1px 7px;border-radius:10px;border:1px solid var(--line);font-size:12px;font-weight:600}
.pill.apply{color:var(--apply);border-color:var(--apply)}
.pill.maybe{color:var(--maybe);border-color:var(--maybe)}
main{flex:1;min-height:0;display:flex;flex-direction:column}
iframe#frame{flex:1;width:100%;border:none;background:var(--bg)}
#docPane{flex:1;overflow:auto;padding:22px 28px 48px}
.docCard{max-width:960px;margin:0 auto;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:24px 28px}
.docCard h1,.docCard h2,.docCard h3{margin:16px 0 8px;line-height:1.3}
.docCard h1{font-size:20px;margin-top:0;border-bottom:1px solid var(--line);padding-bottom:8px}
.docCard h2{font-size:16px;border-bottom:1px solid var(--line);padding-bottom:4px}
.docCard h3{font-size:14px}
.docCard p{margin:8px 0}
.docCard ul,.docCard ol{margin:6px 0 10px;padding-left:20px}
.docCard li{margin:3px 0}
.docCard blockquote{margin:10px 0;padding:6px 12px;border-left:3px solid var(--acc);background:var(--bg);color:var(--mut)}
.docCard code{background:var(--tag-bg);padding:1px 5px;border-radius:4px;font-family:ui-monospace,Consolas,monospace;font-size:12.5px}
.docCard pre{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:12px;overflow:auto;font-family:ui-monospace,Consolas,monospace;font-size:12.5px;line-height:1.45}
.docCard table{border-collapse:collapse;width:100%;margin:12px 0;font-size:13px;display:block;overflow-x:auto}
.docCard th,.docCard td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}
.docCard th{background:var(--bg);font-weight:600}
.docCard a{color:var(--acc)}
.docCard a.btn{display:inline-block;margin-top:8px;padding:6px 12px;border:1px solid var(--acc);border-radius:6px;text-decoration:none;font-weight:600}
/* Phones: report tables become cards with the column name on each cell; the Fit column is left out (the shortlist keeps it). */
@media(max-width:720px){
  html,body{height:100dvh}
  header{padding:8px 10px}
  .subbar{flex-wrap:nowrap;overflow-x:auto;padding:6px 10px}
  .subbar>*{flex:none}
  .prep-desktop{display:none!important}
  .prep-sel{display:inline-flex;flex:1 1 auto;min-width:0}
  #docPane{padding:10px}
  .docCard{padding:14px 14px}
  .docCard table,.docCard tbody,.docCard td{display:block;width:100%}
  .docCard tr{display:block}
  .docCard thead{display:none}
  .docCard tr{border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:4px 10px}
  .docCard td{border:none;padding:3px 0}
  .docCard td[data-label]:not([data-label=""])::before{content:attr(data-label);display:block;font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.03em}
  .docCard td[data-k="fit"]{display:none}
  /* Section tabs move to a bottom bar, where a thumb reaches them. */
  nav.seg{position:fixed;left:8px;right:8px;bottom:max(8px,env(safe-area-inset-bottom,0px));z-index:5;justify-content:space-around;flex-wrap:nowrap;background:var(--card);padding:4px;box-shadow:0 4px 16px rgba(0,0,0,.10)}
  :root[data-theme="dark"] nav.seg{box-shadow:0 4px 18px rgba(0,0,0,.45)}
  nav.seg button{flex:1 1 0;min-height:44px;padding:8px 4px;font-size:13px;text-align:center}
  .ico{display:inline}.lbl{display:none}
  select.ctl,a.ctl,button.ctl{min-height:44px}
  select.ctl{font-size:16px}
  #popOut{min-width:44px;justify-content:center}
  select#docSel{flex:1 1 auto;min-width:0}
  .right{flex:1 1 100%;justify-content:space-between}
  .pill{border-color:transparent;background:var(--tag-bg)}
  .subbar .ctl{min-height:44px}
  main{padding-bottom:calc(68px + env(safe-area-inset-bottom,0px))}
}
@media(max-width:720px) and (prefers-color-scheme:dark){:root:not([data-theme="light"]) nav.seg{box-shadow:0 4px 18px rgba(0,0,0,.45)}}
</style>
</head>
<body>
<header>
  <div class="left">
    <h1 id="hubTitle">Job Dashboard</h1>
    <span id="liveBadge" title="Live local server — changes save directly to disk" role="status" aria-label="Live local server connected" hidden></span>
    <nav class="seg" id="nav" aria-label="Dashboard sections"></nav>
    <select class="ctl" id="runSel" aria-label="Select triage run" title="Select triage run" hidden></select>
  </div>
  <div class="right">
    <select class="ctl" id="docSel" aria-label="Open document" title="Open document in this tab"></select>
    <a class="ctl" id="popOut" href="#" target="_blank" rel="noopener" aria-label="Open current view in a new tab" title="Open current view in a new tab"><span class="ico" aria-hidden="true">&#8599;</span><span class="lbl">Open in new tab</span></a>
    <button class="ctl" id="themeBtn" type="button"></button>
  </div>
</header>

<div class="subbar" id="subbar" hidden></div>

<main>
  <iframe id="frame" title="Workspace View"></iframe>
  <div id="docPane" hidden><div class="docCard" id="docCard"></div></div>
</main>

<script>
const DATA = __DATA__;

// Theme
const root = document.documentElement, themeBtn = document.getElementById("themeBtn");
let savedTheme = null;
try { savedTheme = localStorage.getItem("jobs_hub_theme"); } catch(e) {}
function applyTheme() {
  const cur = savedTheme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const lbl = cur === "dark" ? "Switch to light mode" : "Switch to dark mode";
  root.setAttribute("data-theme", cur);
  themeBtn.innerHTML = cur === "dark" ? '<span aria-hidden="true">\u2600</span> Light' : '<span aria-hidden="true">\u263E</span> Dark';
  themeBtn.setAttribute("aria-label", lbl);
  themeBtn.title = lbl;
  sendTheme();
}
// Framed pages cannot be styled from here (file:// origins are opaque), so tell them the theme.
function sendTheme() {
  const win = document.getElementById("frame").contentWindow;
  if (win) win.postMessage({ type: "jobs-hub-theme", theme: root.getAttribute("data-theme") }, "*");
}
document.getElementById("frame").addEventListener("load", sendTheme);
// Every framed page sends this when it loads; prep pages add their own address.
window.addEventListener("message", e => {
  const frameEl = document.getElementById("frame");
  if (!frameEl || e.source !== frameEl.contentWindow || !e.data || e.data.type !== "jobs-hub-theme-request") return;
  sendTheme();
  syncPrepTab(e.data.href);
});
themeBtn.onclick = () => {
  const cur = root.getAttribute("data-theme") || "light";
  savedTheme = cur === "dark" ? "light" : "dark";
  try { localStorage.setItem("jobs_hub_theme", savedTheme); } catch(e) {}
  applyTheme();
};
applyTheme();
{
  const meta = [DATA.version ? "job-kit " + DATA.version : "", DATA.generated_at ? "updated " + DATA.generated_at : ""].filter(Boolean).join(" · ");
  if (meta) document.getElementById("hubTitle").title = meta;
}
// Live local-server connection (injected in memory by serve_dashboard.py on 127.0.0.1 only)
(() => {
  const live = window.__JOBKIT_LIVE__;
  const badge = document.getElementById("liveBadge");
  if (!live || typeof live.connect !== "function") return;
  live.connect(
    () => { if (badge) badge.hidden = false; },
    () => { if (badge) badge.hidden = true; }
  );
})();

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
}

function inlineMd(s) {
  const codes = [];
  let out = esc(s).replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(c) - 1}\u0000`);
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  out = out.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[Number(i)]}</code>`);
  return out;
}

const encodePath = p => String(p || "").split("/").map(encodeURIComponent).join("/");

function splitTableRow(line) {
  const raw = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  const cells = [];
  let cur = "", inCodeSpan = false;
  for (let i = 0; i < raw.length; i++) {
    if (raw[i] === "`") { inCodeSpan = !inCodeSpan; cur += "`"; }
    else if (raw[i] === "\\" && raw[i + 1] === "|") { cur += "|"; i++; }
    else if (raw[i] === "|" && !inCodeSpan) { cells.push(cur.trim()); cur = ""; }
    else cur += raw[i];
  }
  cells.push(cur.trim());
  return cells;
}

function renderMd(md) {
  const lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
  let html = "", listStack = [], inCode = false, fenceChar = "", fenceLen = 0, inTbl = false, hdr = [];
  // "Fit (required skills ...)" -> "Fit": the column's name, used as the mobile label and key.
  const colName = c => String(c || "").replace(/\s*\(.*$/, "").trim();
  const colKey = c => colName(c).split(/\s+/)[0].toLowerCase();
  const closeTopList = () => {
    const f = listStack.pop();
    if (f.liOpen) html += "</li>";
    html += `</${f.tag}>`;
  };
  const closeLists = (toIndent = -1) => {
    while (listStack.length && listStack[listStack.length - 1].indent > toIndent) {
      closeTopList();
    }
  };
  const closeTbl = () => { if (inTbl) { html += "</tbody></table>"; inTbl = false; hdr = []; } };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (inCode) {
      const closeRe = new RegExp(`^ {0,3}${fenceChar}{${fenceLen},}[ \\t]*$`);
      if (closeRe.test(line)) { html += "</code></pre>"; inCode = false; fenceChar = ""; fenceLen = 0; }
      else html += esc(line) + "\n";
      continue;
    }
    const fm = /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(line);
    if (fm && !(fm[1][0] === "`" && fm[2].includes("`"))) {
      closeLists(); closeTbl();
      fenceChar = fm[1][0]; fenceLen = fm[1].length; inCode = true;
      html += "<pre><code>";
      continue;
    }
    if (!line.trim()) { closeLists(); closeTbl(); continue; }
    if (line.trim().startsWith("|") && line.includes("|", 1)) {
      closeLists();
      const cells = splitTableRow(line);
      if (cells.every(c => /^:?-{1,}:?$/.test(c))) continue;
      if (!inTbl) {
        hdr = cells.map(colName);
        html += "<table><thead><tr>" + cells.map(c => `<th data-k="${esc(colKey(c))}">${inlineMd(c)}</th>`).join("") + "</tr></thead><tbody>";
        inTbl = true;
      } else {
        html += "<tr>" + cells.map((c, j) => `<td data-label="${esc(hdr[j] || "")}" data-k="${esc(colKey(hdr[j]))}">${inlineMd(c)}</td>`).join("") + "</tr>";
      }
      continue;
    }
    closeTbl();
    const hm = line.match(/^(#{1,6})\s+(.*)$/);
    if (hm) {
      closeLists();
      const lvl = Math.min(6, hm[1].length + 1);
      html += `<h${lvl}>${inlineMd(hm[2])}</h${lvl}>`;
      continue;
    }
    if (line.startsWith("> ")) { closeLists(); html += `<blockquote>${inlineMd(line.slice(2))}</blockquote>`; continue; }
    const lm = line.match(/^(\s*)(?:([-*+])|(\d+)[.)])\s+(.*)$/);
    if (lm) {
      const indent = lm[1].replace(/\t/g, "  ").length;
      const tag = lm[2] ? "ul" : "ol";
      if (!listStack.length || indent > listStack[listStack.length - 1].indent) {
        html += `<${tag}>`;
        listStack.push({ tag, indent, liOpen: false });
      } else {
        closeLists(indent);
        const top = listStack[listStack.length - 1];
        if (!top) {
          html += `<${tag}>`;
          listStack.push({ tag, indent, liOpen: false });
        } else if (top.indent === indent && top.tag === tag) {
          if (top.liOpen) { html += "</li>"; top.liOpen = false; }
        } else if (top.indent === indent && top.tag !== tag) {
          closeTopList();
          html += `<${tag}>`;
          listStack.push({ tag, indent, liOpen: false });
        } else {
          html += `<${tag}>`;
          listStack.push({ tag, indent, liOpen: false });
        }
      }
      html += `<li>${inlineMd(lm[4])}`;
      listStack[listStack.length - 1].liOpen = true;
      continue;
    }
    closeLists();
    html += `<p>${inlineMd(line)}</p>`;
  }
  closeLists(); closeTbl();
  if (inCode) html += "</code></pre>";
  return html;
}

// State
let state = { view: "shortlist", runIdx: 0, docId: "", prepRel: "", showArchivedPrep: false };
try {
  const saved = JSON.parse(localStorage.getItem("jobs_hub_state") || "null");
  if (saved && typeof saved === "object") state = { ...state, ...saved };
} catch(e) {}
if (!Number.isInteger(state.runIdx) || state.runIdx < 0 || state.runIdx >= DATA.triage_runs.length) state.runIdx = 0;
if (state.view === "prep" && !DATA.prep.length) state.view = "shortlist";
if (state.view === "apps" && !DATA.applications) state.view = "shortlist";
if (state.view === "report" && !DATA.triage_runs[state.runIdx]?.report_md) state.view = "shortlist";
const STATUS_RANK = { offer: 0, interview: 1, screening: 2, applied: 3, ready: 4, outreach: 5 };
function prepSection(p) {
  return p.section || (p.group === "Shared" ? "shared" : "active");
}
function orderedPrep() {
  const active = DATA.prep.filter(p => prepSection(p) === "active").sort((a, b) =>
    (STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9) ||
    (a.next_date || "9999-99-99").localeCompare(b.next_date || "9999-99-99") ||
    a.group.localeCompare(b.group) || (a.short_label || a.label).localeCompare(b.short_label || b.label)
  );
  const shared = DATA.prep.filter(p => prepSection(p) === "shared");
  const archived = DATA.prep.filter(p => prepSection(p) === "archived");
  return { active, shared, archived, all: [...active, ...shared, ...archived] };
}
function prepChipText(p) {
  const short = p.short_label || p.label;
  if (prepSection(p) === "shared") return short;
  return short === p.group ? p.group : `${p.group} · ${short}`;
}
function fmtShortDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
  return m ? `${m[3]}.${m[2]}` : "";
}
const currentPrep = () => {
  const o = orderedPrep();
  return o.all.find(p => p.rel === state.prepRel) || o.active[0] || o.shared[0] || o.all[0];
};

function saveState() {
  try { localStorage.setItem("jobs_hub_state", JSON.stringify(state)); } catch(e) {}
}

const nav = document.getElementById("nav");
const subbar = document.getElementById("subbar");
const frame = document.getElementById("frame");
const docPane = document.getElementById("docPane");
const docCard = document.getElementById("docCard");
const docSel = document.getElementById("docSel");
const runSel = document.getElementById("runSel");
const popOut = document.getElementById("popOut");

// Populate runs dropdown
if (DATA.triage_runs.length) {
  runSel.innerHTML = DATA.triage_runs.map((r, i) => `<option value="${i}">${esc(r.name)}</option>`).join("");
  runSel.onchange = () => {
    state.runIdx = Number(runSel.value);
    if (state.view === "report" && !DATA.triage_runs[state.runIdx]?.report_md) state.view = "shortlist";
    render();
  };
}

// Populate docs dropdown
docSel.innerHTML = '<option value="">Documents</option>' +
  DATA.docs.map(d => `<option value="${esc(d.id)}">${esc(d.label)}</option>`).join("");
docSel.onchange = () => {
  if (!docSel.value) return;
  state.view = "doc";
  state.docId = docSel.value;
  render();
};

function renderNav() {
  const items = [
    { id: "shortlist", label: "Jobs" },
    ...(DATA.triage_runs[state.runIdx]?.report_md ? [{ id: "report", label: "Report" }] : []),
    ...(DATA.applications ? [{ id: "apps", label: "Applications", count: DATA.applications.active }] : []),
    ...(DATA.prep.length ? [{ id: "prep", label: "Prep" }] : [])
  ];
  nav.innerHTML = items.map(it => {
    const cntTip = it.id === "apps" && it.count != null ? `${it.count} active application${it.count === 1 ? "" : "s"}` : "";
    const cntHtml = it.count != null ? `<span class="cnt"${cntTip ? ` title="${esc(cntTip)}" aria-label="${esc(cntTip)}"` : ""}>${it.count}</span>` : "";
    return `<button type="button" class="${state.view === it.id ? "active" : ""}" data-v="${it.id}"${state.view === it.id ? ' aria-current="page"' : ""}>${esc(it.label)}${cntHtml}</button>`;
  }).join("");
  nav.querySelectorAll("button").forEach(b => {
    b.onclick = () => { state.view = b.dataset.v; render(); };
  });
}

function renderSubbar() {
  const showRun = (state.view === "shortlist" || state.view === "report") && DATA.triage_runs.length > 0;
  runSel.hidden = !showRun;
  if (showRun) runSel.value = String(state.runIdx);

  if (state.view === "prep") {
    const cur = currentPrep();
    const { active, shared, archived } = orderedPrep();
    const showArch = Boolean(state.showArchivedPrep || (cur && prepSection(cur) === "archived"));
    const chipHtml = (p, clsExtra = "") => {
      const idx = DATA.prep.indexOf(p);
      const isCur = p === cur;
      const dt = p.status === "interview" ? fmtShortDate(p.next_date) : "";
      const tip = [p.label, p.status ? `status: ${p.status}` : "", p.next_date ? `next: ${p.next_date}` : ""].filter(Boolean).join(" · ");
      return `<button type="button" class="ctl${clsExtra}${isCur ? " active" : ""}" data-p="${idx}" title="${esc(tip)}"${isCur ? ' aria-pressed="true"' : ""}><bdi>${esc(prepChipText(p))}</bdi>${dt ? `<span class="pdt" title="${esc("Next interview: " + p.next_date)}">${esc(dt)}</span>` : ""}</button>`;
    };
    const optHtml = p => {
      const idx = DATA.prep.indexOf(p);
      const dt = p.status === "interview" ? fmtShortDate(p.next_date) : "";
      return `<option value="${idx}"${p === cur ? " selected" : ""}>${esc(prepChipText(p))}${dt ? ` (${esc(dt)})` : ""}</option>`;
    };
    const desktopParts = [];
    if (active.length) desktopParts.push(`<div class="pgrp prep-desktop"><span class="plbl">Active</span>${active.map(p => chipHtml(p)).join("")}</div>`);
    if (active.length && shared.length) desktopParts.push(`<span class="psep prep-desktop" aria-hidden="true"></span>`);
    if (shared.length) desktopParts.push(`<div class="pgrp prep-desktop"><span class="plbl">General</span>${shared.map(p => chipHtml(p)).join("")}</div>`);
    if (archived.length) {
      if (active.length || shared.length) desktopParts.push(`<span class="psep prep-desktop" aria-hidden="true"></span>`);
      desktopParts.push(`<button type="button" class="ctl prep-desktop" id="archToggle" aria-expanded="${showArch}">Archived (${archived.length}) ${showArch ? "\u25B4" : "\u25BE"}</button>`);
      if (showArch) desktopParts.push(`<div class="pgrp prep-desktop">${archived.map(p => chipHtml(p, " archived")).join("")}</div>`);
    }
    const groups = [
      active.length ? `<optgroup label="Active">${active.map(optHtml).join("")}</optgroup>` : "",
      shared.length ? `<optgroup label="General">${shared.map(optHtml).join("")}</optgroup>` : "",
      archived.length ? `<optgroup label="Archived">${archived.map(optHtml).join("")}</optgroup>` : "",
    ].filter(Boolean).join("");
    subbar.hidden = false;
    subbar.innerHTML = desktopParts.join("") + `<select class="ctl prep-sel" id="prepSel" aria-label="Select prep page">${groups}</select>`;
    subbar.querySelectorAll("button[data-p]").forEach(b => {
      b.onclick = () => { state.prepRel = DATA.prep[Number(b.dataset.p)].rel; render(); };
    });
    const archBtn = document.getElementById("archToggle");
    if (archBtn) archBtn.onclick = () => {
      const nextOpen = !showArch;
      state.showArchivedPrep = nextOpen;
      if (!nextOpen && cur && prepSection(cur) === "archived") {
        const fallback = active[0] || shared[0];
        if (fallback) state.prepRel = fallback.rel;
      }
      render();
    };
    const prepSel = document.getElementById("prepSel");
    if (prepSel) {
      if (cur && cur.next_date) prepSel.title = "Next interview: " + cur.next_date;
      else prepSel.title = "Select prep page";
      prepSel.onchange = () => { state.prepRel = DATA.prep[Number(prepSel.value)].rel; render(); };
    }
    return;
  }
  if ((state.view === "shortlist" || state.view === "report") && !DATA.triage_runs.length) {
    subbar.hidden = false;
    subbar.innerHTML = "<span>No triage runs found yet.</span>";
    return;
  }
  if (state.view === "report" && DATA.triage_runs.length) {
    const c = DATA.triage_runs[state.runIdx].counts;
    const countsHtml = [
      c.Apply ? `<span class="pill apply">${c.Apply} Apply</span>` : "",
      c["Apply-Pending"] ? `<span class="pill apply" style="border-style:dashed">${c["Apply-Pending"]} Apply-Pending</span>` : "",
      c.Maybe ? `<span class="pill maybe">${c.Maybe} Maybe</span>` : "",
      `<span class="pill">${c.Skip} Skip</span>`,
      c.seen_skip ? `<span class="pill">${c.seen_skip} seen-skip</span>` : ""
    ].filter(Boolean).join("");
    subbar.hidden = false;
    subbar.innerHTML = `<div class="pills">${countsHtml}</div>`;
    return;
  }
  subbar.hidden = true;
}

// What the frame holds. Not frame.src: that goes stale when a link inside the frame navigates it.
let shownSrc = "";
function showInFrame(target) {
  if (shownSrc !== target) { shownSrc = target; frame.src = target; }
}

// A link inside a prep page opened another prep page: select its tab.
function syncPrepTab(href) {
  if (state.view !== "prep" || frame.hidden || !href) return;
  const path = u => decodeURIComponent(new URL(u, location.href).pathname);
  const item = DATA.prep.find(p => p.kind !== "md" && path(encodePath(p.rel)) === path(href));
  if (!item || item === currentPrep()) return;
  state.prepRel = item.rel;
  shownSrc = encodePath(item.rel);
  render();
}

function render() {
  saveState();
  renderNav();
  renderSubbar();
  docSel.value = state.view === "doc" ? state.docId : "";
  docCard.removeAttribute("dir");

  if (state.view === "shortlist") {
    const run = DATA.triage_runs[state.runIdx];
    docPane.hidden = true;
    frame.hidden = !run;
    if (run) {
      const target = encodePath(run.shortlist) + "?embed=1";
      showInFrame(target);
      popOut.href = encodePath(run.shortlist); popOut.hidden = false;
    } else popOut.hidden = true;
  } else if (state.view === "apps" && DATA.applications) {
    docPane.hidden = true;
    frame.hidden = false;
    const target = encodePath(DATA.applications.html) + "?embed=1";
    showInFrame(target);
    popOut.href = encodePath(DATA.applications.html); popOut.hidden = false;
  } else if (state.view === "prep") {
    const item = currentPrep();
    const isMd = item.kind === "md";
    frame.hidden = isMd;
    docPane.hidden = !isMd;
    if (isMd) {
      docCard.setAttribute("dir", "auto");
      docCard.innerHTML = renderMd(item.text || "");
    } else {
      const target = encodePath(item.rel);
      showInFrame(target);
    }
    popOut.href = encodePath(item.rel); popOut.hidden = false;
  } else if (state.view === "report") {
    const run = DATA.triage_runs[state.runIdx];
    frame.hidden = true;
    docPane.hidden = false;
    docCard.setAttribute("dir", "auto");
    docCard.innerHTML = run && run.report_md ? renderMd(run.report_md) : "<p>No report available.</p>";
    popOut.href = run && run.report_rel ? encodePath(run.report_rel) : "#";
    popOut.hidden = !(run && run.report_rel);
  } else if (state.view === "doc") {
    const doc = DATA.docs.find(d => d.id === state.docId) || DATA.docs[0];
    if (!doc) { state.view = "shortlist"; return render(); }
    popOut.href = encodePath(doc.rel); popOut.hidden = false;
    if (doc.kind === "pdf" && matchMedia("(max-width: 720px)").matches) {
      // Phones usually do not show a PDF inside a frame: offer the file itself.
      frame.hidden = true;
      docPane.hidden = false;
      docCard.innerHTML = `<h2>${esc(doc.label)}</h2><p><a class="btn" href="${esc(encodePath(doc.rel))}" target="_blank" rel="noopener">Open PDF</a></p>`;
    } else if (doc.kind === "pdf") {
      docPane.hidden = true;
      frame.hidden = false;
      const target = encodePath(doc.rel);
      showInFrame(target);
    } else if (doc.kind === "code") {
      frame.hidden = true;
      docPane.hidden = false;
      docCard.innerHTML = `<h2>${esc(doc.label)}</h2><pre><code>${esc(doc.text || "")}</code></pre>`;
    } else {
      frame.hidden = true;
      docPane.hidden = false;
      docCard.setAttribute("dir", "auto");
      docCard.innerHTML = renderMd(doc.text || "");
    }
  }
}

function applyHashView() {
  const h = (location.hash || "").replace(/^#/, "").toLowerCase();
  const map = { jobs: "shortlist", shortlist: "shortlist", apps: "apps", prep: "prep", report: "report" };
  const target = map[h];
  if (!target) return false;
  if (target === "prep" && !DATA.prep.length) return false;
  if (target === "apps" && !DATA.applications) return false;
  if (target === "report" && !DATA.triage_runs[state.runIdx]?.report_md) return false;
  state.view = target;
  return true;
}
window.addEventListener("hashchange", () => { if (applyHashView()) render(); });
applyHashView();

matchMedia("(max-width: 720px)").addEventListener("change", () => {
  if (state.view === "doc") render();
});
render();
</script>
</body>
</html>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs-folder", default=".", help="user jobs folder (default: current directory)")
    ap.add_argument("--config", help="optional job-kit.config.md (default: <jobs-folder>/job-kit.config.md)")
    ap.add_argument("--out", help="output HTML path (default: <jobs-folder>/index.html)")
    a = ap.parse_args()

    root = Path(a.jobs_folder).resolve()
    out = Path(a.out).resolve() if a.out else (root / "index.html")
    refuse_inside_skill(out)

    cfg_path = Path(a.config).resolve() if a.config else (root / "job-kit.config.md")
    data = gather_workspace(root, cfg_path if cfg_path.is_file() else None)
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    out.write_text(HTML_TEMPLATE.replace("__DATA__", payload), encoding="utf-8")
    print(f"wrote {out} ({len(data['triage_runs'])} triage runs, {len(data['docs'])} docs, {len(data['prep'])} prep pages)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
