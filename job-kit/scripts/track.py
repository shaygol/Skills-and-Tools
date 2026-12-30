#!/usr/bin/env python3
"""Application tracker: what was sent, to whom, when, with which resume, and where it stands.

The data lives in the user's jobs folder, never in this skill:
    <jobs folder>/Applications/applications.json   (a backup .bak is kept before every write)

    python track.py --jobs-folder J add --company X --role Y [--job-id N] [--link URL] [--status applied]
                    [--date YYYY-MM-DD] [--channel "..."] [--contact "..."] [--resume FILE] [--cover-letter FILE]
                    [--triage FOLDER] [--note "..."] [--next YYYY-MM-DD --action "..."]
    python track.py --jobs-folder J add --triage FOLDER --job-id N [...]   (company, role, link, verdict from the triage run)
    python track.py --jobs-folder J update <ref> [--status S] [--date D] [--note "..."] [--next D --action "..."]
                    [--channel ...] [--contact ...] [--resume FILE] [--cover-letter FILE] [--link URL]
    python track.py --jobs-folder J list [--all]       active applications (closed ones with --all)
    python track.py --jobs-folder J due [--today D]    follow-ups due, and applications with no reply for a long time
    python track.py --jobs-folder J scan               resumes built in company folders that are not tracked yet
    python track.py --jobs-folder J page [--out FILE]  rebuild Applications/applications.html

<ref> is the application id, the job ID, or a word from the company or role that matches one application.
--jobs-folder defaults to the config's jobs_folder (--config), then JOB_KIT_HOME, then the working folder.
A resume or cover letter given to add/update is copied to <company folder>/Sent/<date> - <file name>, so the
exact version that was sent is kept even when the working copy changes later; its SHA-256 is stored too.
Standard library only.
"""
import argparse, datetime as dt, hashlib, json, os, re, shutil, sys

STATUSES = ["outreach", "ready", "applied", "screening", "interview", "offer", "accepted", "rejected", "withdrawn", "no-response"]
CLOSED = {"accepted", "rejected", "withdrawn", "no-response"}
# default next step after each status: (days, action)
NEXT = {"outreach": (3, "Follow up on outreach"), "ready": (2, "Send the application"), "applied": (7, "Follow up if there is no reply"),
        "screening": (5, "Ask for an update if there is no news"), "interview": (5, "Ask for an update if there is no news"),
        "offer": (3, "Answer the offer")}
STALE_DAYS = 30  # applied and nothing since: suggest marking it no-response


def today():
    return dt.date.today().isoformat()


def parse_date(s):
    if not s:
        return None
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        sys.exit(f"bad date '{s}': use YYYY-MM-DD")


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import maybe_rebuild_index, refuse_inside_skill


def read_config(path):
    cfg = {}
    if path and os.path.isfile(path):
        for line in open(path, encoding="utf-8", errors="replace"):
            m = re.match(r"^([A-Za-z_]+):\s*(.*?)\s*(?:\s#.*)?$", line.rstrip("\n"))
            if m:
                cfg[m.group(1)] = m.group(2).strip("\"'")
    return cfg


class Store:
    def __init__(self, jobs):
        self.jobs = os.path.abspath(jobs)
        self.dir = os.path.join(self.jobs, "Applications")
        self.path = os.path.join(self.dir, "applications.json")
        refuse_inside_skill(self.path)
        if os.path.isfile(self.path):
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
        else:
            self.data = {"version": 1, "applications": []}
        self.apps = self.data.setdefault("applications", [])

    def save(self):
        os.makedirs(self.dir, exist_ok=True)
        if os.path.isfile(self.path):
            shutil.copy2(self.path, self.path + ".bak")
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def rel(self, p):
        """Store paths relative to the jobs folder, with forward slashes, so the file works on any machine."""
        ap = os.path.abspath(p)
        r = os.path.relpath(ap, self.jobs) if ap.startswith(self.jobs + os.sep) else ap
        return r.replace(os.sep, "/")

    def find(self, ref):
        ref_l = ref.lower()
        exact = [a for a in self.apps if a["id"] == ref or (a.get("job_id") and a["job_id"] == ref)]
        if exact:
            return exact[0]
        hits = [a for a in self.apps if ref_l in (a["company"] + " " + a["role"]).lower()]
        active = [a for a in hits if a["status"] not in CLOSED]
        if len(hits) == 1 or len(active) == 1:
            return (hits if len(hits) == 1 else active)[0]
        if not hits:
            sys.exit(f"no application matches '{ref}'")
        sys.exit(f"'{ref}' matches {len(hits)} applications, use the id:\n" + "\n".join(f"  {a['id']}  {a['company']} - {a['role']} ({a['status']})" for a in hits))


def slug(s):
    s = re.sub(r"[^a-z0-9֐-׿]+", "-", s.lower()).strip("-")
    return s[:40] or "x"


def company_dir(store, company):
    """The existing company folder (case-insensitive, prefix match like the pre-filter) or a new one."""
    c = company.lower().strip()
    for d in sorted(os.listdir(store.jobs)) if os.path.isdir(store.jobs) else []:
        full = os.path.join(store.jobs, d)
        if os.path.isdir(full) and c and (d.lower() == c or c.startswith(d.lower() + " ") or d.lower().startswith(c)):
            return full
    return os.path.join(store.jobs, re.sub(r'[<>:"/\\|?*]', "", company).strip() or "Company")


def snapshot(store, app, path, when):
    if not os.path.isfile(path):
        sys.exit(f"file not found: {path}")
    h = hashlib.sha256(open(path, "rb").read()).hexdigest()
    sent = os.path.join(company_dir(store, app["company"]), "Sent")
    os.makedirs(sent, exist_ok=True)
    dest = os.path.join(sent, f"{when} - {os.path.basename(path)}")
    if not (os.path.isfile(dest) and hashlib.sha256(open(dest, "rb").read()).hexdigest() == h):
        n = 2
        base, ext = os.path.splitext(dest)
        while os.path.exists(dest):
            dest = f"{base} ({n}){ext}"
            n += 1
        shutil.copy2(path, dest)
    return {"path": store.rel(path), "sent_copy": store.rel(dest), "sha256": h[:16], "date": when}


def from_triage(folder, job_id):
    pf = os.path.join(folder, "prefilter.json")
    if not os.path.isfile(pf):
        sys.exit(f"no prefilter.json in {folder}")
    rows = {r["id"]: r for r in json.load(open(pf, encoding="utf-8"))["rows"]}
    if job_id not in rows:
        sys.exit(f"job {job_id} is not in {pf}")
    r = rows[job_id]
    vp = os.path.join(folder, "verdicts.json")
    v = json.load(open(vp, encoding="utf-8")).get(job_id, {}) if os.path.isfile(vp) else {}
    return r, v


def set_status(app, status, when, note=None):
    if status not in STATUSES:
        sys.exit(f"status must be one of: {', '.join(STATUSES)}")
    old = app.get("status")
    app["status"] = status
    if status == "applied" and not app.get("applied"):
        app["applied"] = when
    app["events"].append({"date": when, "type": "status", "status": status,
                          "note": note or (f"{old} -> {status}" if old and old != status else status)})
    if status in CLOSED:
        app["next"] = None
    elif status in NEXT:
        days, action = NEXT[status]
        app["next"] = {"date": (parse_date(when) + dt.timedelta(days=days)).isoformat(), "action": action}


def apply_common(store, app, a, when):
    for k in ("channel", "contact", "link"):
        v = getattr(a, k.replace("-", "_"), None)
        if v:
            app[k] = v
    if a.resume:
        app["resume"] = snapshot(store, app, a.resume, when)
        app["events"].append({"date": when, "type": "file", "note": "resume: " + app["resume"]["sent_copy"]})
    if a.cover_letter:
        app["cover_letter"] = snapshot(store, app, a.cover_letter, when)
        app["events"].append({"date": when, "type": "file", "note": "cover letter: " + app["cover_letter"]["sent_copy"]})


def find_triage_match(jobs_folder, company, role):
    """Best-effort lookup in Triage/*/prefilter.json (newest first) when --triage was not given."""
    tdir = os.path.join(jobs_folder, "Triage")
    if not os.path.isdir(tdir) or not company or not role:
        return None, None, None
    c_low, r_low = company.lower().strip(), role.lower().strip()
    for name in sorted(os.listdir(tdir), reverse=True):
        if name.startswith("_"):
            continue
        sub = os.path.join(tdir, name)
        pf = os.path.join(sub, "prefilter.json")
        if not os.path.isfile(pf):
            continue
        try:
            rows = json.load(open(pf, encoding="utf-8")).get("rows", [])
        except (OSError, ValueError):
            continue
        for r in rows:
            rc, rt = (r.get("company") or "").lower(), (r.get("title") or "").lower()
            if (c_low in rc or rc in c_low) and (r_low == rt or (len(r_low) >= 6 and r_low in rt)):
                vp = os.path.join(sub, "verdicts.json")
                v = json.load(open(vp, encoding="utf-8")).get(r["id"], {}) if os.path.isfile(vp) else {}
                return sub, r, v
    return None, None, None


def cmd_add(store, a):
    when = (parse_date(a.date) or dt.date.today()).isoformat()
    tri = {}
    if a.triage:
        if not a.job_id:
            sys.exit("--triage needs --job-id")
        r, v = from_triage(a.triage, a.job_id)
        a.company = a.company or r["company"]
        a.role = a.role or r["title"]
        a.link = a.link or r.get("link")
        tri = {"folder": store.rel(a.triage), "verdict": v.get("verdict", ""), **({"check_days": True} if v.get("check_days") else {}), "reason": v.get("reason", ""),
               "page": store.rel(os.path.join(a.triage, "jobs.html"))}
    elif a.company and a.role and not a.job_id:
        tfolder, r, v = find_triage_match(store.jobs, a.company, a.role)
        if r:
            a.job_id = r["id"]
            a.link = a.link or r.get("link")
            tri = {"folder": store.rel(tfolder), "verdict": v.get("verdict", ""), **({"check_days": True} if v.get("check_days") else {}), "reason": v.get("reason", ""),
                   "page": store.rel(os.path.join(tfolder, "jobs.html"))}
    if not a.company or not a.role:
        sys.exit("add needs --company and --role (or --triage and --job-id)")
    if a.job_id and any(x.get("job_id") == a.job_id for x in store.apps):
        sys.exit(f"job {a.job_id} is already tracked; use update")
    base = f"{when}-{slug(a.company)}-{slug(a.role)}"
    aid, n = base, 2
    while any(x["id"] == aid for x in store.apps):
        aid, n = f"{base}-{n}", n + 1
    app = {"id": aid, "company": a.company, "role": a.role, "job_id": a.job_id or "", "link": a.link or "",
           "channel": "", "contact": "", "status": "", "applied": "", "next": None, "events": [], "created": when}
    if tri:
        app["triage"] = tri
    apply_common(store, app, a, when)
    set_status(app, a.status or "applied", when, a.note)
    if a.next:
        app["next"] = {"date": parse_date(a.next).isoformat(), "action": a.action or "Follow up"}
    store.apps.append(app)
    store.save()
    print(f"added {aid} ({app['status']}); next: {fmt_next(app)}")


def cmd_update(store, a):
    app = store.find(a.ref)
    when = (parse_date(a.date) or dt.date.today()).isoformat()
    apply_common(store, app, a, when)
    if a.status:
        set_status(app, a.status, when, a.note)
    elif a.note:
        app["events"].append({"date": when, "type": "note", "note": a.note})
    if a.next:
        app["next"] = {"date": parse_date(a.next).isoformat(), "action": a.action or "Follow up"}
    elif a.done:
        app["events"].append({"date": when, "type": "follow-up", "note": (app.get("next") or {}).get("action", "follow-up done")})
        app["next"] = None
    store.save()
    print(f"updated {app['id']} ({app['status']}); next: {fmt_next(app)}")


def fmt_next(app):
    n = app.get("next")
    return f"{n['date']} {n['action']}" if n else "none"


def last_date(app):
    return max([e["date"] for e in app["events"]] or [app.get("created", "")])


def table(apps):
    if not apps:
        print("(none)")
        return
    for x in sorted(apps, key=lambda x: ((x.get("next") or {}).get("date") or "9999", x["company"])):
        print(f"{x['id']}\n    {x['company']} - {x['role']} | {x['status']} | applied {x.get('applied') or '-'} | "
              f"resume {(x.get('resume') or {}).get('sent_copy', '-')} | next {fmt_next(x)}")


def cmd_list(store, a):
    table([x for x in store.apps if a.all or x["status"] not in CLOSED])


def due_items(apps, ref):
    out = []
    for x in apps:
        if x["status"] in CLOSED:
            continue
        n = x.get("next")
        if n and n.get("date") and n["date"] <= ref.isoformat():
            out.append((x, f"{n['action']} (due {n['date']})"))
        elif x["status"] == "applied" and (ref - parse_date(last_date(x))).days >= STALE_DAYS:
            out.append((x, f"no news for {(ref - parse_date(last_date(x))).days} days: mark no-response?"))
    return out


def cmd_due(store, a):
    ref = parse_date(a.today) or dt.date.today()
    items = due_items(store.apps, ref)
    if not items:
        print("nothing due")
    for x, why in items:
        print(f"{x['id']}: {x['company']} - {x['role']} [{x['status']}]: {why}")


def cmd_scan(store, a):
    """Resumes built in company folders (Build output) with no application tracked for that company."""
    tracked = {x["company"].lower() for x in store.apps}
    skip = {"triage", "templates", "profiles", "backup", "job-kit", "applications", "node_modules"}
    found = 0
    for d in sorted(os.listdir(store.jobs)):
        full = os.path.join(store.jobs, d)
        if not os.path.isdir(full) or d.lower() in skip or d.startswith("."):
            continue
        if any(t.startswith(d.lower()) or d.lower().startswith(t) for t in tracked):
            continue
        pdfs = [f for f in os.listdir(full) if f.lower().startswith("resume") and f.lower().endswith(".pdf")]
        if pdfs:
            found += 1
            print(f"{d}: not tracked; resume(s): " + ", ".join(pdfs))
    if not found:
        print("every company folder with a resume is tracked")


def cmd_page(store, a):
    out = a.out or os.path.join(store.dir, "applications.html")
    refuse_inside_skill(out)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if not os.path.isfile(store.path):
        store.save()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_results_page
    sys.argv = ["build_results_page", "--applications", store.path, "--jobs-folder", store.jobs,
                "--out", out, "--title", "Applications"]
    build_results_page.main()
    maybe_rebuild_index(store.jobs)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs-folder")
    ap.add_argument("--config")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def fields(p):
        p.add_argument("--date", help="when it happened (default today)")
        p.add_argument("--status", choices=STATUSES)
        p.add_argument("--channel", help="how it was sent: LinkedIn Easy Apply, company site, referral, recruiter, email")
        p.add_argument("--contact", help="who it went to: name and role, or the recruiter's company")
        p.add_argument("--link")
        p.add_argument("--resume", help="the resume file that was sent")
        p.add_argument("--cover-letter", dest="cover_letter")
        p.add_argument("--note")
        p.add_argument("--next", help="date of the next step (YYYY-MM-DD)")
        p.add_argument("--action", help="what the next step is")

    p = sub.add_parser("add"); fields(p)
    p.add_argument("--company"); p.add_argument("--role"); p.add_argument("--job-id", dest="job_id")
    p.add_argument("--triage", help="triage run folder (with prefilter.json) this job came from")
    p = sub.add_parser("update"); fields(p); p.add_argument("ref")
    p.add_argument("--done", action="store_true", help="the next step was done (clears it)")
    p = sub.add_parser("list"); p.add_argument("--all", action="store_true")
    p = sub.add_parser("due"); p.add_argument("--today")
    sub.add_parser("scan")
    p = sub.add_parser("page"); p.add_argument("--out")
    a = ap.parse_args()

    cfg = read_config(a.config)
    jobs = a.jobs_folder or (cfg.get("jobs_folder") if cfg.get("jobs_folder") and os.path.isdir(cfg["jobs_folder"]) else None) \
        or (os.path.dirname(os.path.abspath(a.config)) if a.config else None) or os.environ.get("JOB_KIT_HOME") or os.getcwd()
    # A mistyped folder must not read as "nothing due" or start a second tracker.
    if not os.path.isdir(jobs):
        sys.exit(f"jobs folder not found: {jobs}")
    store = Store(jobs)
    {"add": cmd_add, "update": cmd_update, "list": cmd_list, "due": cmd_due, "scan": cmd_scan, "page": cmd_page}[a.cmd](store, a)
    if a.cmd in ("add", "update"):  # keep the page current after every change
        a.out = None
        cmd_page(store, a)


if __name__ == "__main__":
    sys.exit(main())
