#!/usr/bin/env python3
"""Check that a resume review report left nothing out. Read-only, standard library only.

    python check_review.py --report "<report.md>" --resume "<resume.md>" --pdf "<resume.pdf>" [--answers DIR]

The reviewers' answers are read from "<report name> - reviewers/R1.md" to "R6.md" next to the report.
It checks that every finding has one decision (FIX, REJECT or CLOSED) in a table row, every FIX is also
listed under the fixes, every experience bullet has a table row, and the report names the PDF by its
SHA-256. It checks coverage, not whether the decisions are right.
"""
import argparse, hashlib, os, re, sys

REVIEWERS = range(1, 7)
DECISION = re.compile(r"\b(FIX|REJECT|CLOSED)\b")


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def plain(text):
    """Lower-case words only, so quotes, bold marks and dashes do not matter."""
    return " ".join(re.findall(r"\w+", text.replace("&amp;", "&").lower()))


def bullet_openings(resume):
    """How each experience bullet starts: its bold lead-in, or its first five words."""
    out, inside = [], False
    for line in resume.splitlines():
        if re.match(r"##? ", line):
            inside = "experience" in line.lower()
        m = re.match(r"\s*[-*] +(.+)", line)
        if inside and m:
            lead = re.match(r"\*\*(.+?)\*\*", m.group(1))
            out.append(plain(lead.group(1)) if lead else " ".join(plain(m.group(1)).split()[:5]))
    return out


def check(report, resume, answers, pdf_sha):
    """Return (problems, notes). `answers` maps the reviewer number to the saved answer."""
    problems, notes = [], []
    lines = report.splitlines()
    rows = [line for line in lines if line.lstrip().startswith("|")]
    if not answers:
        problems.append("no saved reviewer answers (R1.md to R6.md)")
    for n in REVIEWERS:
        if n not in answers:
            notes.append(f"reviewer {n} has no saved answer: the report must say so")
            continue
        if "VERDICT:" not in answers[n]:
            problems.append(f"R{n}.md has no VERDICT line: not an answer in the agreed format")
        for fid in dict.fromkeys(re.findall(rf"(?m)^\W*(R{n}-\d+)\b", answers[n])):
            named = re.compile(rf"\b{fid}\b")
            decided = [(r, set(DECISION.findall(r))) for r in rows if named.search(r) and DECISION.search(r)]
            kinds = set().union(*(k for _, k in decided))
            if not decided:
                problems.append(f"{fid} has no decision in the report")
            elif len(kinds) > 1:
                problems.append(f"{fid} has more than one decision: {', '.join(sorted(kinds))}")
            elif kinds == {"FIX"} and sum(bool(named.search(line)) for line in lines) <= len(decided):
                problems.append(f"{fid} is marked FIX but no fix names it")
    openings = bullet_openings(resume)
    if not openings:
        problems.append("no experience bullets found in the resume")
    row_text = [f" {plain(r)} " for r in rows]
    problems += [f'no table row for the bullet "{b}"' for b in openings if not any(f" {b} " in r for r in row_text)]
    if pdf_sha[:12] not in report.lower():
        problems.append(f"the report does not name the reviewed PDF by its SHA-256 ({pdf_sha[:12]}...)")
    return problems, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", required=True)
    ap.add_argument("--resume", required=True, help="Markdown copy of the resume")
    ap.add_argument("--pdf", required=True, help="the PDF that was reviewed")
    ap.add_argument("--answers", help='folder with R1.md to R6.md (default: "<report name> - reviewers")')
    a = ap.parse_args()
    folder = a.answers or os.path.splitext(a.report)[0] + " - reviewers"
    for path in (a.report, a.resume, a.pdf):
        if not os.path.isfile(path):
            sys.exit(f"file not found: {path}")
    files = {n: os.path.join(folder, f"R{n}.md") for n in REVIEWERS}
    answers = {n: read(p) for n, p in files.items() if os.path.isfile(p)}
    with open(a.pdf, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    problems, notes = check(read(a.report), read(a.resume), answers, sha)
    for note in notes:
        print("NOTE:", note)
    for p in problems:
        print("MISSING:", p)
    if problems:
        sys.exit(1)
    print("OK: every finding has a decision and every bullet is covered")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    main()
