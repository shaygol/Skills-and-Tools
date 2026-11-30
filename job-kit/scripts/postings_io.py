#!/usr/bin/env python3
"""Saved postings: one JSON line per job in <postings folder>/postings.jsonl.

Every source (crawl_postings.py, fetch_careers.py, the browser pane, pasted text) writes through this
module, so nothing downstream knows where a posting came from. A job is one line, appended and flushed
as soon as it is read, so a run that stops half way keeps everything it had read, and a crash can lose
at most the line being written. Older folders with one `<Company> - <id>.md` file per job are still read.

Record fields: id, title, company, location, mode, posted, link, source, body (the description).

Command line (for the browser pane and pasted postings, so nobody writes JSON by hand):
    python postings_io.py add --folder DIR --id ID --title T --company C --location L [--mode M] [--posted P]
                              [--link URL] [--source S] --body-file FILE      (--body-file - reads stdin)
    python postings_io.py list --folder DIR
    python postings_io.py convert --folder DIR      # old .md files -> postings.jsonl (the .md files stay)
"""
import argparse
import json
import os
import re
import sys

NAME = "postings.jsonl"
FIELDS = ("id", "title", "company", "location", "mode", "posted", "link", "source", "body")
_MD_KEYS = {"company": "company", "location": "location", "work mode": "mode", "posted": "posted",
            "link": "link", "job id": "id", "source": "source"}


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def parse_md(path):
    """The old one-file-per-job format: `# Title`, header lines, a blank line, then the description."""
    lines = _read(path).splitlines()
    d = {k: "" for k in FIELDS}
    i, seen = 0, False
    if lines and lines[0].startswith("# "):
        d["title"] = lines[0][2:].strip()
        i = 1
    while i < len(lines):
        m = re.match(r"^([A-Za-z ]+):\s*(.*)$", lines[i])
        if m and m.group(1).strip().lower() in _MD_KEYS:
            d[_MD_KEYS[m.group(1).strip().lower()]] = m.group(2).strip()
            seen = True
            i += 1
        elif not lines[i].strip():
            i += 1
            if seen:
                break
        else:
            break
    d["body"] = "\n".join(lines[i:]).strip()
    if not d["id"]:
        m = re.search(r"/jobs/view/(\d+)", d["link"]) or re.search(r"(\d{8,})", os.path.basename(path))
        d["id"] = m.group(1) if m else os.path.basename(path)
    d["file"] = os.path.basename(path)
    return d


def _legacy_files(folder):
    if not os.path.isdir(folder):
        return []
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".md"))


def _jsonl_records(folder, filename=NAME):
    path = os.path.join(folder, filename)
    out = []
    if not os.path.isfile(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                print(f"{path}: line {n} is not valid JSON, skipped", file=sys.stderr)
                continue
            if isinstance(r, dict) and r.get("id"):
                out.append({k: str(r.get(k) or "") for k in FIELDS} | {"file": filename})
    return out


def load(folder):
    """All postings in the folder (or a direct .jsonl file), old .md files first, then postings.jsonl."""
    if os.path.isfile(folder):
        return _jsonl_records(os.path.dirname(folder), os.path.basename(folder))
    return [parse_md(p) for p in _legacy_files(folder)] + _jsonl_records(folder)


def known_ids(folder):
    """Ids already saved, without reading descriptions twice: used to skip a job on a rerun."""
    ids = {r["id"] for r in _jsonl_records(folder)}
    for p in _legacy_files(folder):
        m = re.search(r" - (.+)\.md$", os.path.basename(p))
        if m:
            ids.add(m.group(1))
    return ids


def add(folder, rec):
    """Append one posting. The line is flushed to disk before returning."""
    rec = {k: str(rec.get(k) or "").strip() if k != "body" else str(rec.get("body") or "").strip() for k in FIELDS}
    if not rec["id"] or not rec["title"]:
        raise ValueError("a posting needs at least an id and a title")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, NAME)
    torn = False  # a run that died mid-line leaves no newline: start on a fresh line so the next posting survives
    if os.path.getsize(path) if os.path.exists(path) else 0:
        with open(path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            torn = f.read(1) != b"\n"
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(("\n" if torn else "") + json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return rec["id"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a_ = sub.add_parser("add")
    a_.add_argument("--folder", required=True)
    for k in FIELDS[:-1]:
        a_.add_argument("--" + k, default="")
    a_.add_argument("--body-file", required=True, help="file with the full description, or - for stdin")
    for name in ("list", "convert"):
        s = sub.add_parser(name)
        s.add_argument("--folder", required=True)
    a = ap.parse_args()
    if a.cmd == "add":
        body = sys.stdin.read() if a.body_file == "-" else _read(a.body_file)
        if a.id in known_ids(a.folder):
            print(f"{a.id} is already saved, skipped")
            return
        rec = {k: getattr(a, k) for k in FIELDS[:-1]}
        rec["body"] = body
        print("saved", add(a.folder, rec))
    elif a.cmd == "list":
        rows = load(a.folder)
        for r in rows:
            print(f"{r['id']}\t{r['company']}\t{r['title']}\t{r['location']}")
        print(f"{len(rows)} postings")
    else:
        have = {r["id"] for r in _jsonl_records(a.folder)}
        n = 0
        for p in _legacy_files(a.folder):
            r = parse_md(p)
            if r["id"] not in have:
                add(a.folder, r)
                have.add(r["id"])
                n += 1
        print(f"converted {n} postings into {os.path.join(a.folder, NAME)}")


if __name__ == "__main__":
    main()
