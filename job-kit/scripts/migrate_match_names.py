#!/usr/bin/env python3
"""One-time migration: rename the old match values in a jobs folder to High / Medium / Low.

    python migrate_match_names.py --jobs-folder J [--dry-run]

Apply -> High, Apply-Pending -> High with "check_days": true, Maybe -> Medium, Skip -> Low, and the
pre-filter statuses skip-hint -> low-hint and seen-skip -> seen-low. It converts the JSON files and
reports of every Triage run and the triage record of tracked applications, rebuilds the pages, and
first saves the original files in match-names-backup-<date>.zip in the jobs folder. Postings are not
touched. A second run finds nothing to change.
"""
import argparse, contextlib, datetime as dt, io, json, os, re, sys, zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import maybe_rebuild_index, refuse_inside_skill

VALUES = {"Apply": "High", "Apply-Pending": "High", "Maybe": "Medium", "Skip": "Low"}
STATUSES = {"skip-hint": "low-hint", "seen-skip": "seen-low"}
TEXT_KEYS = {"reason", "reasons", "hints", "question", "notes"}
# "Apply" is also an ordinary verb and a link label ("Apply to it", "Easy Apply", "[Apply](...)"): those stay.
APPLY = re.compile(r"(?<!Easy )(?<!\w)Apply\b(?!-Pending)(?!\]\()(?! (?:to|for|now|by|here|online|via|through|on|at|with|the|your|this|directly)\b)")


def text(s):
    """Rename the old words in prose, leaving links alone."""
    parts = re.split(r"(https?://\S+)", s)
    for i in range(0, len(parts), 2):
        t = parts[i].replace("High (Apply)", "High")
        t = APPLY.sub("High", t)
        t = re.sub(r"\bApply-Pending\b", "High \u00b7 check days", t)
        t = re.sub(r"\bMaybe\b", "Medium", t)
        t = re.sub(r"\bSkip\b", "Low", t)
        t = re.sub(r"\b([Pp])reviously [Ss]kipped\b", r"\1reviously Low", t)
        t = re.sub(r"\b([Ss])een-skip\b", r"\1een-low", t)
        t = re.sub(r"\bskip([- ]hints?)\b", r"low\1", t)
        parts[i] = t
    return "".join(parts)


def convert(x):
    if isinstance(x, list):
        return [convert(v) for v in x]
    if not isinstance(x, dict):
        return x
    out = {}
    for k, v in x.items():
        if k == "verdict" and isinstance(v, str) and v in VALUES:
            out[k] = VALUES[v]
            if v == "Apply-Pending":
                out["check_days"] = True
        elif k == "status" and isinstance(v, str) and v in STATUSES:
            out[k] = STATUSES[v]
        elif k in TEXT_KEYS and isinstance(v, str):
            out[k] = text(v)
        elif k in TEXT_KEYS and isinstance(v, list) and all(isinstance(i, str) for i in v):
            out[k] = [text(i) for i in v]
        else:
            out[k] = convert(v)
    return out


def convert_applications(data):
    """Only the copy of the triage result; the user's own notes and history stay as written."""
    for app in data.get("applications", []) if isinstance(data, dict) else []:
        if isinstance(app.get("triage"), dict):
            app["triage"] = convert(app["triage"])
    return data


def plan(jobs):
    """{path: new text} for every file that changes."""
    triage, changes = jobs / "Triage", {}
    runs = [d for d in sorted(triage.iterdir()) if d.is_dir() and not d.name.startswith("_")] if triage.is_dir() else []
    jsons = [(p, convert) for d in runs for p in [*d.glob("*.json"), *d.glob("batches/*.json")]]
    jsons += [(jobs / "Applications" / n, convert_applications) for n in ("applications.json", "applications.json.bak")]
    for p, fn in jsons:
        if not p.is_file():
            continue
        raw = p.read_text(encoding="utf-8")
        try:
            old = json.loads(raw)
        except ValueError as e:
            sys.exit(f"{p} is not valid JSON ({e}); nothing was changed")
        new = fn(json.loads(raw))
        if new != old:
            changes[p] = json.dumps(new, ensure_ascii=False, indent=2)
    for p in [*(triage.glob("Triage - *.md") if triage.is_dir() else []), *(p for d in runs for p in d.glob("*.md"))]:
        if p.is_file():
            raw = p.read_text(encoding="utf-8")
            if text(raw) != raw:
                changes[p] = text(raw)
    return runs, changes


def backup(jobs, paths):
    stem, n = f"match-names-backup-{dt.date.today().isoformat()}", 1
    target = jobs / f"{stem}.zip"
    while target.exists():
        n += 1
        target = jobs / f"{stem}-{n}.zip"
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            z.write(p, p.relative_to(jobs).as_posix())
    with zipfile.ZipFile(target) as z:
        if z.testzip() or len(z.namelist()) != len(paths):
            sys.exit(f"the backup {target} is not complete; nothing was changed")
    return target


def rebuild(jobs, runs):
    import build_results_page, track
    apps = jobs / "Applications" / "applications.json"
    for d in runs:
        if not (d / "prefilter.json").is_file():
            continue
        argv = sys.argv
        sys.argv = ["build_results_page", "--prefilter", str(d / "prefilter.json"), "--verdicts", str(d / "verdicts.json"),
                    "--out", str(d / "jobs.html"), "--title", re.sub(r" - \d{4}-\d{2}-\d{2}$", "", d.name)]
        if apps.is_file():
            sys.argv += ["--applications", str(apps)]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                build_results_page.main()
        finally:
            sys.argv = argv
    if apps.is_file():
        argv = sys.argv
        sys.argv = ["track", "--jobs-folder", str(jobs), "page"]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                track.main()
        finally:
            sys.argv = argv
    maybe_rebuild_index(str(jobs))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs-folder", required=True)
    ap.add_argument("--dry-run", action="store_true", help="list the files that would change")
    a = ap.parse_args()
    refuse_inside_skill(a.jobs_folder)
    jobs = Path(a.jobs_folder).resolve()
    if not jobs.is_dir():
        sys.exit(f"no such folder: {jobs}")
    runs, changes = plan(jobs)
    if a.dry_run or not changes:
        for p in changes:
            print(p.relative_to(jobs).as_posix())
        print(f"{len(changes)} files to change")
        return 0
    saved = backup(jobs, list(changes))
    for p, new in changes.items():
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(new, encoding="utf-8", newline="\n")
        os.replace(tmp, p)
    rebuild(jobs, runs)
    print(f"changed {len(changes)} files; the originals are in {saved}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
