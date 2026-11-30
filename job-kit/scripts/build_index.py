#!/usr/bin/env python3
"""Scan a user's jobs folder and generate a unified index.html hub.

Usage:
    python build_index.py --jobs-folder DIR [--config job-kit.config.md] [--out DIR/index.html]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

SKIP_FILES = {"index.html", "desktop.ini", ".DS_Store", "Thumbs.db"}


def refuse_inside_skill(path: Path) -> None:
    skill = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    p = os.path.realpath(str(path))
    if (p == skill or p.startswith(skill + os.sep)) and not p.startswith(os.path.join(skill, "private") + os.sep):
        sys.exit(f"refusing to write inside the skill folder ({p}); use your jobs folder or a 'private/' folder")


def parse_config_paths(config_path: Path | None) -> dict[str, str]:
    if not config_path or not config_path.is_file():
        return {}
    out: dict[str, str] = {}
    for raw in config_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("  #")[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#") or line.startswith(" "):
            continue
        m = re.match(r"^(master|general_resume):\s*(.+)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip("\"'")
    return out


def gather_triage_runs(root: Path) -> list[dict]:
    triage_dir = root / "Triage"
    if not triage_dir.exists():
        return []
    runs = []
    for sub in sorted(triage_dir.iterdir(), key=lambda p: p.name, reverse=True):
        if not sub.is_dir():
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

        counts = {"Apply": 0, "Maybe": 0, "Skip": 0, "seen_skip": 0}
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
            if v in ("Apply", "Maybe", "Skip"):
                counts[v] += 1
            elif r.get("status") == "seen-skip":
                counts["seen_skip"] += 1

        runs.append({
            "name": sub.name,
            "shortlist": shortlist.relative_to(root).as_posix(),
            "report": report.relative_to(root).as_posix() if report.exists() else "",
            "counts": counts,
        })
    return runs


def gather_workspace(root: Path, config_path: Path | None) -> dict:
    cfg = parse_config_paths(config_path)
    quick_links = []
    candidates = [
        ("General Resume (PDF)", cfg.get("general_resume", "")),
        ("Master Resume", cfg.get("master", "")),
        ("Config", "job-kit.config.md"),
        ("Applications", "Applications/applications.html"),
    ]
    for label, rel in candidates:
        if rel and (root / rel).is_file():
            quick_links.append({"label": label, "rel": Path(rel).as_posix()})

    return {
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "quick": quick_links,
        "triage_runs": gather_triage_runs(root),
    }


HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Jobs Hub</title>
<style>
:root{
  --bg:#f6f8fa;--card:#ffffff;--fg:#1f2328;--mut:#59636e;--line:#d0d7de;
  --acc:#0969da;--acc-bg:#ddf4ff;--tag-bg:#eff1f3;
}
@media(prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --bg:#0d1117;--card:#161b22;--fg:#e6edf3;--mut:#8b949e;--line:#30363d;
    --acc:#58a6ff;--acc-bg:#1f6feb26;--tag-bg:#21262d;
  }
}
:root[data-theme="dark"]{
  --bg:#0d1117;--card:#161b22;--fg:#e6edf3;--mut:#8b949e;--line:#30363d;
  --acc:#58a6ff;--acc-bg:#1f6feb26;--tag-bg:#21262d;
}
*{box-sizing:border-box}
html,body{height:100%;margin:0;font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg)}
body{display:flex;flex-direction:column}
header{background:var(--card);border-bottom:1px solid var(--line);padding:10px 20px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}
.left,.right,.runbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
h1{margin:0;font-size:17px;font-weight:650}
button,a.btn,select{padding:5px 10px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg);font:inherit;font-size:13px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:5px}
button:hover,a.btn:hover{border-color:var(--acc);color:var(--acc)}
#shortlistPane{flex:1;display:flex;flex-direction:column;min-height:0}
.runbar .meta{color:var(--mut);font-size:13px}
iframe#frame{flex:1;width:100%;border:none;background:var(--bg)}
</style>
</head>
<body>
<header>
  <div class="left">
    <h1>Jobs Hub</h1>
    <div class="runbar" id="runbar"></div>
  </div>
  <div class="right" id="quick">
    <span id="gen" style="font-size:12px;color:var(--mut)"></span>
    <button id="themeBtn" type="button">Theme</button>
  </div>
</header>

<section id="shortlistPane">
  <iframe id="frame" title="Triage Shortlist"></iframe>
</section>

<script>
const DATA = __DATA__;

const root = document.documentElement;
const savedTheme = localStorage.getItem("jobs_hub_theme");
if (savedTheme) root.setAttribute("data-theme", savedTheme);
document.getElementById("themeBtn").onclick = () => {
  const cur = root.getAttribute("data-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const next = cur === "dark" ? "light" : "dark";
  root.setAttribute("data-theme", next);
  localStorage.setItem("jobs_hub_theme", next);
};
document.getElementById("gen").textContent = "Updated " + DATA.generated_at;

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
}

const qEl = document.getElementById("quick");
DATA.quick.forEach(q => {
  const a = document.createElement("a");
  a.className = "btn";
  a.href = encodeURI(q.rel);
  a.target = "_blank";
  a.textContent = q.label;
  qEl.insertBefore(a, document.getElementById("gen"));
});

let activeRun = DATA.triage_runs[0] || null;
function renderRunbar() {
  const bar = document.getElementById("runbar");
  const frame = document.getElementById("frame");
  if (!DATA.triage_runs.length) {
    bar.innerHTML = '<span class="meta">No triage runs found yet.</span>';
    frame.hidden = true;
    return;
  }
  const opts = DATA.triage_runs.map((r, i) =>
    `<option value="${i}" ${r === activeRun ? "selected" : ""}>${esc(r.name)}</option>`
  ).join("");
  const c = activeRun.counts;
  const summary = `${c.Apply} Apply · ${c.Maybe} Maybe · ${c.Skip} Skip` + (c.seen_skip ? ` · ${c.seen_skip} seen-skip` : "");
  bar.innerHTML = `
    <select id="runSel">${opts}</select>
    <span class="meta">${esc(summary)}</span>
    ${activeRun.report ? `<a class="btn" href="${encodeURI(activeRun.report)}" target="_blank">Report (.md)</a>` : ""}
    <a class="btn" href="${encodeURI(activeRun.shortlist)}" target="_blank">Standalone</a>
  `;
  document.getElementById("runSel").onchange = e => {
    activeRun = DATA.triage_runs[Number(e.target.value)];
    renderRunbar();
  };
  frame.src = encodeURI(activeRun.shortlist);
}

renderRunbar();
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
    print(f"wrote {out} ({len(data['triage_runs'])} triage runs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
