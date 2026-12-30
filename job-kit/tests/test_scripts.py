"""Script tests on fake fixtures and local mock servers. Nothing here touches the network or the
user's own files."""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, types, unittest, urllib.error, zipfile

import helpers as h
postings_io = h.load("postings_io")

FIX = h.FIXTURES
POSTINGS = os.path.join(FIX, "sample-postings.jsonl")
CONFIG = os.path.join(FIX, "config.md")
MASTER = os.path.join(FIX, "master.md")


def no_sleep(mod):
    """Make a script's pacing instant for the test (the pacing itself is not under test here)."""
    mod.time = types.SimpleNamespace(time=lambda: 0.0, sleep=lambda s: None, strftime=__import__("time").strftime,
                                     gmtime=__import__("time").gmtime)
    return mod


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jobkit-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)


# ---------------------------------------------------------------- triage_prefilter + result page

class PrefilterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="jobkit-test-")
        jobs = os.path.join(cls.tmp, "jobs")
        os.makedirs(os.path.join(jobs, "Theta"))
        with open(os.path.join(jobs, "Theta", "notes.md"), "w", encoding="utf-8") as f:
            f.write("Applied to job 1000000009 on 2026-01-07.\n")
        os.makedirs(os.path.join(jobs, "Zeta"))  # a folder that does not name the job
        cls.out = os.path.join(cls.tmp, "out")
        cls.code, cls.stdout, cls.stderr = h.run_main(h.load("triage_prefilter"), [
            "--postings", POSTINGS, "--config", CONFIG, "--master", MASTER, "--jobs-folder", jobs, "--out", cls.out])
        cls.pf = json.load(open(os.path.join(cls.out, "prefilter.json"), encoding="utf-8"))
        cls.rows = {r["id"]: r for r in cls.pf["rows"]}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def test_runs(self):
        self.assertEqual(self.code, 0, self.stderr)
        for f in ("prefilter.json", "prefilter.md", "jobs.html"):
            self.assertTrue(os.path.isfile(os.path.join(self.out, f)), f)

    def test_counts(self):
        self.assertEqual(self.pf["read"], 12)
        self.assertEqual(self.pf["duplicates_dropped"], 1)
        self.assertEqual(self.pf["reposts_merged"], 1)
        self.assertEqual(len(self.pf["rows"]), 10)
        self.assertEqual(self.pf["candidate_years"], 7)

    def test_statuses(self):
        want = {"1000000001": "review", "1000000003": "review", "gh-55": "review", "1000000004": "low-hint",
                "1000000005": "low-hint", "1000000006": "low-hint", "1000000007": "unread",
                "1000000008": "low-hint", "1000000009": "in-progress", "1000000010": "low-hint"}
        self.assertEqual({k: r["status"] for k, r in self.rows.items()}, want)

    def test_sort_order(self):
        order = {"review": 0, "low-hint": 1, "unread": 2, "in-progress": 3}
        ranks = [order[r["status"]] for r in self.pf["rows"]]
        self.assertEqual(ranks, sorted(ranks))

    def test_link_cleaned_and_repost_noted(self):
        r = self.rows["1000000001"]
        self.assertEqual(r["link"], "https://www.linkedin.com/jobs/view/1000000001/")
        self.assertTrue(any("1000000002" in x for x in r["hints"]))
        self.assertEqual((r["matched"], r["required"]), (3, 3))

    def test_commute_tiers(self):
        self.assertEqual(self.rows["1000000001"]["commute"], "near")
        self.assertEqual(self.rows["1000000008"]["commute"], "near")  # nearby_cities
        self.assertEqual(self.rows["1000000003"]["commute"], "train")  # "Tel Aviv-Yafo" matches "Tel Aviv"
        self.assertEqual(self.rows["1000000003"]["location_check"], "ok-train")
        self.assertEqual(self.rows["1000000004"]["location_check"], "fail")  # onsite in a train city
        self.assertEqual(self.rows["1000000010"]["commute"], "far")
        self.assertEqual(self.rows["1000000010"]["location_check"], "fail")

    def test_onsite_in_home_city_is_ok(self):
        self.assertEqual(self.rows["gh-55"]["location_check"], "ok")
        self.assertEqual(self.rows["1000000005"]["location_check"], "ok")

    def test_levels_and_gaps(self):
        self.assertEqual(self.rows["1000000005"]["level"], "below")
        self.assertEqual(self.rows["1000000006"]["level"], "above")
        self.assertEqual(self.rows["1000000008"]["gaps"], ["Go", "Kubernetes"])

    def test_injection_is_flagged(self):
        self.assertTrue(any("embedded instruction" in x for x in self.rows["1000000008"]["hints"]))

    def test_company_folder(self):
        self.assertIn("company folder exists and names this job", self.rows["1000000009"]["reasons"])
        self.assertTrue(any("company folder exists but does not name" in x for x in self.rows["1000000008"]["hints"]))

    def test_other_sources_kept(self):
        r = self.rows["gh-55"]
        self.assertEqual(r["source"], "greenhouse careers page")
        self.assertEqual(r["link"], "https://boards.greenhouse.io/eta/jobs/55")
        self.assertEqual(self.rows["1000000003"]["source"], "LinkedIn")

    def test_outputs_carry_no_personal_or_private_text(self):
        for f in ("prefilter.json", "prefilter.md", "jobs.html"):
            text = h.read(os.path.join(self.out, f))
            with self.subTest(file=f):
                for s in ("Alex Example", "alex@example.com", "Private Working Notes", "Nothing here may reach"):
                    self.assertNotIn(s, text)

    def test_first_page_is_self_contained(self):
        html = h.read(os.path.join(self.out, "jobs.html"))
        self.assertEqual(h.network_loads(html), [])
        self.assertEqual(html.lower().count("</script"), 1, "posting text broke out of the data block")
        _, data = h.page_data(html)
        self.assertEqual(len(data["rows"]), 10)
        self.assertEqual({r["v"] for r in data["rows"]}, {"To rank", "Unread", "In progress"})
        zeta = next(r for r in data["rows"] if r["id"] == "1000000008")
        self.assertIn("</script><script>alert(1)</script>", zeta["desc"], "posting text must survive as plain text")

    def test_refuses_to_write_inside_the_skill(self):
        code, _, err = h.run_main(h.load("triage_prefilter"), [
            "--postings", POSTINGS, "--config", CONFIG, "--master", MASTER, "--out", os.path.join(h.SKILL, "out-test")])
        self.assertNotEqual(code, 0)
        self.assertIn("refusing", err)
        self.assertFalse(os.path.exists(os.path.join(h.SKILL, "out-test")))

    def test_result_page_with_verdicts(self):
        ver = {"1000000001": {"verdict": "High", "reason": "C++ and DPDK match", "strengths": ["C++", "DPDK"], "gaps": []},
               "1000000003": {"verdict": "Medium", "reason": "train city", "question": "Is there a shuttle?"},
               "1000000004": {"verdict": "Low", "reason": "onsite in a train city"},
               "9999999999": {"verdict": "High", "reason": "not in this run"}}
        vp = os.path.join(self.tmp, "verdicts.json")
        json.dump(ver, open(vp, "w", encoding="utf-8"))
        page = os.path.join(self.tmp, "page.html")
        code, out, err = h.run_main(h.load("build_results_page"), [
            "--prefilter", os.path.join(self.out, "prefilter.json"), "--verdicts", vp, "--postings", POSTINGS,
            "--out", page, "--title", "Run <b>1</b>"])
        self.assertEqual(code, 0, err)
        html = h.read(page)
        self.assertEqual(h.network_loads(html), [])
        self.assertNotIn("<b>1</b>", html)
        # Sortable headers expose their state and take the keyboard; Esc clears search; print styles exist.
        for needle in ('setAttribute("aria-sort"', 'th.tabIndex=0', 'e.key==="Escape"', "@media print"):
            self.assertIn(needle, html)
        _, data = h.page_data(html)
        v = {r["id"]: r for r in data["rows"]}
        self.assertEqual((v["1000000001"]["v"], v["1000000003"]["v"], v["1000000004"]["v"]), ("High", "Medium", "Low"))
        self.assertEqual(v["1000000001"]["strengths"], ["C++", "DPDK"])
        self.assertEqual(v["1000000003"]["question"], "Is there a shuttle?")
        self.assertNotIn("9999999999", v)
        self.assertEqual([sum(1 for r in data["rows"] if r["v"] == k) for k in ("High", "Medium", "Low")], [1, 1, 1])
        self.assertIn("10 postings", data["summary"])
        self.assertTrue(v["1000000001"]["desc"].startswith("About the role"), "page shows the posting text, not its header")

    def test_mode_label(self):
        ml = h.load("build_results_page").mode_label
        self.assertEqual(ml(""), ("Work mode not stated", ""))
        self.assertEqual(ml("unknown"), ("Work mode not stated", ""))
        self.assertEqual(ml(None), ("Work mode not stated", ""))
        self.assertEqual(ml("Hybrid"), ("Hybrid", ""))
        for spelling in ("On-site", "on site", "Onsite", "onsite"):
            self.assertEqual(ml(spelling)[0], "Onsite", spelling)
        self.assertEqual(ml("On-site (cached)")[0], "Onsite (company policy)")
        self.assertEqual(ml("Hybrid (cached)"), ("Hybrid (company policy)", "Hybrid, from the company policy, not the posting"))
        short, note = ml("Hybrid, 3 days (web/policy; verify if 2 days possible) (cached)")
        self.assertEqual(short, "Hybrid, 3 days (company policy, unconfirmed)")
        self.assertIn("verify if 2 days possible", note)
        self.assertNotIn("web/policy", short + note)
        self.assertNotIn("cached", short + note)
        short, note = ml("Hybrid, 2-3 days (team-driven)")
        self.assertEqual(short, "Hybrid, 2-3 days")
        self.assertIn("team-driven", note)

    def test_result_page_refuses_skill_folder(self):
        code, _, _ = h.run_main(h.load("build_results_page"), [
            "--prefilter", os.path.join(self.out, "prefilter.json"), "--out", os.path.join(h.SKILL, "shortlist-test.html")])
        self.assertNotEqual(code, 0)
        self.assertFalse(os.path.exists(os.path.join(h.SKILL, "shortlist-test.html")))


# ---------------------------------------------------------------- track.py (application tracker)

class TrackTest(Tmp):
    def setUp(self):
        super().setUp()
        self.jobs = os.path.join(self.tmp, "jobs")
        os.makedirs(os.path.join(self.jobs, "Acme"))
        self.cv = os.path.join(self.jobs, "Acme", "Resume - Alex - Acme.pdf")
        with open(self.cv, "wb") as f:
            f.write(b"%PDF-1.4 fake")
        self.run_pf = os.path.join(self.jobs, "Triage", "run")
        code, _, err = h.run_main(h.load("triage_prefilter"), [
            "--postings", POSTINGS, "--config", CONFIG, "--master", MASTER, "--jobs-folder", self.jobs, "--out", self.run_pf])
        self.assertEqual(code, 0, err)

    def track(self, *args):
        return h.run_main(h.load("track"), ["--jobs-folder", self.jobs] + list(args))

    def apps(self):
        return json.load(open(os.path.join(self.jobs, "Applications", "applications.json"), encoding="utf-8"))["applications"]

    def test_readme_documents_every_data_field(self):
        import re
        readme = h.read(os.path.join(h.SKILL, "README.md")).replace("\r\n", "\n")
        doc = readme.split("## Data files\n")[1].split("\n## ")[0]
        table, rest = doc.split("**A `rows` entry")
        rows_doc, apps_doc = rest.split("**An `applications` entry")
        names = lambda s: {n.rstrip("?") for n in re.findall(r"`([^`]+)`", s)}
        self.track("add", "--triage", self.run_pf, "--job-id", "1000000001", "--resume", self.cv, "--note", "n")
        app = self.apps()[0]
        pf = json.load(open(os.path.join(self.run_pf, "prefilter.json"), encoding="utf-8"))
        used = {k for k in app} | {k for e in app["events"] for k in e}
        for part in ("resume", "next", "triage"):
            used |= set(app[part])
        self.assertEqual(used - names(apps_doc), set(), "applications.json fields missing from the README")
        self.assertEqual(set(h.load("track").STATUSES) - names(apps_doc), set())
        self.assertEqual({k for r in pf["rows"] for k in r} - names(rows_doc), set(), "prefilter.json row fields missing from the README")
        self.assertEqual({r["status"] for r in pf["rows"]} - names(rows_doc), set())
        self.assertEqual((set(pf) | set(postings_io.FIELDS)) - names(table), set())

    def test_missing_jobs_folder_is_an_error(self):
        gone = os.path.join(self.tmp, "typo")
        for script, args in [("track", ["list"]), ("track", ["due"]), ("track", ["add", "--company", "Acme", "--role", "Dev"]),
                             ("build_index", [])]:
            code, out, err = h.run_main(h.load(script), ["--jobs-folder", gone] + args)
            self.assertNotEqual(code, 0, (script, args))
            self.assertIn("jobs folder not found", f"{code}{out}{err}")
        self.assertFalse(os.path.exists(gone))

    def test_add_from_triage_with_resume_copy(self):
        code, out, err = self.track("add", "--triage", self.run_pf, "--job-id", "1000000001", "--date", "2026-01-05",
                                    "--channel", "company site", "--contact", "Recruiter", "--resume", self.cv)
        self.assertEqual(code, 0, err)
        a = self.apps()[0]
        self.assertEqual((a["status"], a["applied"], a["job_id"]), ("applied", "2026-01-05", "1000000001"))
        self.assertTrue(a["company"] and a["role"])
        self.assertEqual(a["next"]["date"], "2026-01-12")
        self.assertEqual(a["triage"]["folder"], "Triage/run")
        sent = os.path.join(self.jobs, *a["resume"]["sent_copy"].split("/"))
        self.assertTrue(os.path.isfile(sent))
        self.assertIn("/Sent/2026-01-05 - ", a["resume"]["sent_copy"])
        self.assertTrue(os.path.isfile(os.path.join(self.jobs, "Applications", "applications.html")))

    def test_update_due_and_close(self):
        self.track("add", "--company", "Acme", "--role", "Senior C++ Engineer", "--date", "2026-01-01")
        code, out, _ = self.track("due", "--today", "2026-01-09")
        self.assertIn("Follow up", out)
        code, _, err = self.track("update", "acme", "--status", "interview", "--date", "2026-01-10",
                                  "--next", "2026-01-15", "--action", "Technical interview")
        self.assertEqual(code, 0, err)
        a = self.apps()[0]
        self.assertEqual((a["status"], a["next"]["action"]), ("interview", "Technical interview"))
        self.track("update", "acme", "--status", "rejected")
        self.assertIsNone(self.apps()[0]["next"])
        _, out, _ = self.track("due", "--today", "2026-02-20")
        self.assertIn("nothing due", out)
        self.assertTrue(os.path.isfile(os.path.join(self.jobs, "Applications", "applications.json.bak")))

    def test_stale_application_is_flagged(self):
        self.track("add", "--company", "Beta Labs", "--role", "Engineer", "--date", "2026-01-01")
        self.track("update", "beta", "--done", "--date", "2026-01-08")
        _, out, _ = self.track("due", "--today", "2026-02-20")
        self.assertIn("no-response", out)

    def test_refs_and_duplicates(self):
        self.track("add", "--company", "Acme", "--role", "Engineer A", "--job-id", "gh-1")
        self.track("add", "--company", "Acme", "--role", "Engineer B")
        code, _, err = self.track("update", "acme", "--note", "x")
        self.assertNotEqual(code, 0)
        self.assertIn("matches 2", err)
        code, _, err = self.track("update", "gh-1", "--note", "called")
        self.assertEqual(code, 0, err)
        code, _, err = self.track("add", "--company", "Acme", "--role", "Again", "--job-id", "gh-1")
        self.assertNotEqual(code, 0)
        self.assertIn("already tracked", err)
        code, _, _ = self.track("update", "nobody", "--note", "x")
        self.assertNotEqual(code, 0)

    def test_refuses_skill_folder(self):
        code, _, err = h.run_main(h.load("track"), ["--jobs-folder", h.SKILL, "add", "--company", "A", "--role", "B"])
        self.assertNotEqual(code, 0)
        self.assertIn("refusing", err)
        self.assertFalse(os.path.exists(os.path.join(h.SKILL, "Applications")))

    def test_triage_marks_tracked_job_and_page_shows_it(self):
        self.track("add", "--triage", self.run_pf, "--job-id", "1000000001")
        out2 = os.path.join(self.tmp, "run2")
        code, _, err = h.run_main(h.load("triage_prefilter"), [
            "--postings", POSTINGS, "--config", CONFIG, "--master", MASTER, "--jobs-folder", self.jobs, "--out", out2])
        self.assertEqual(code, 0, err)
        rows = {r["id"]: r for r in json.load(open(os.path.join(out2, "prefilter.json"), encoding="utf-8"))["rows"]}
        self.assertEqual(rows["1000000001"]["status"], "in-progress")
        html = h.read(os.path.join(out2, "jobs.html"))
        self.assertEqual(h.network_loads(html), [])
        _, data = h.page_data(html)
        self.assertEqual(len(data["apps"]), 1)
        self.assertEqual({r["id"]: r for r in data["rows"]}["1000000001"]["app"]["status"], "applied")

    def test_applications_only_page(self):
        self.track("add", "--company", "Acme", "--role", "Engineer", "--resume", self.cv)
        html = h.read(os.path.join(self.jobs, "Applications", "applications.html"))
        _, data = h.page_data(html)
        self.assertEqual(data["rows"], [])
        self.assertTrue(data["apps"][0]["resume"]["href"].startswith("../Acme/Sent/"))


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.tp = h.load("triage_prefilter")

    def test_parse_config(self):
        cfg = self.tp.parse_config(h.read(CONFIG))
        self.assertEqual(cfg["city"], "Haifa")
        self.assertEqual(cfg["nearby_cities"], ["Kiryat Motzkin"])
        self.assertEqual(cfg["max_office_days_train"], "2")
        self.assertEqual(cfg["github"], [])

    def test_place_and_years(self):
        self.assertEqual(self.tp.place("Ra'anana"), self.tp.place("Raanana"))
        self.assertTrue(self.tp.in_list("Tel Aviv-Yafo", [self.tp.place("Tel Aviv")]))
        self.assertEqual(self.tp.years_asked("3-5 years of C"), (3, 5))
        self.assertEqual(self.tp.years_asked("5+ years"), (5, 5))
        self.assertEqual(self.tp.office_days("Hybrid 3 days"), 3)
        self.assertEqual(self.tp.office_days("Remote"), 0)
        self.assertIsNone(self.tp.office_days("Hybrid"))


# ---------------------------------------------------------------- crawl_postings (mock LinkedIn)

def card(jid, title, company, loc):
    return (f'<li><div class="base-card" data-entity-urn="urn:li:jobPosting:{jid}"><h3 class="base-search-card__title">{title}</h3>'
            f'<h4 class="base-search-card__subtitle"><a href="#">{company}</a></h4>'
            f'<span class="job-search-card__location">{loc}</span>'
            f'<time class="job-search-card__listdate" datetime="2026-01-10">1 day ago</time></div></li>')


def detail(desc, closed=False):
    top = '<figure class="closed-job">No longer accepting applications</figure>' if closed else ""
    return (f'<section>{top}<div class="show-more-less-html__markup">{desc}</div></section>'
            '<li><h3>Seniority level</h3><span class="description__job-criteria-text">Mid-Senior level</span></li>')


class SharedHelpersTest(unittest.TestCase):
    """Helpers used by more than one script live in _common.py, and the scripts use that copy."""

    POLICIES = {"acme": {"default_mode": "onsite", "address": "1 Main St, Petah Tikva", "cities": {
        "Tel Aviv-Yafo": {"mode": "hybrid", "address": "5 Sea Rd, Tel Aviv-Yafo"},
        "Haifa": {"mode": "onsite", "address": "2 Port St, Haifa"},
        "Haifa Bay": {"mode": "remote", "address": "9 Bay Rd, Haifa"},
        "Ramat Gan": {"mode": "hybrid", "address": "3 Tower Ave, Ramat Gan"},
        "Ramat HaSharon": {"mode": "remote", "address": "4 Park Rd, Ramat HaSharon"},
        "Jerusalem": {"address": "7 Hill St, Jerusalem"}}}}

    def setUp(self):
        self.common = h.load("_common")
        self.tp = h.load("triage_prefilter")

    def mode_and_address(self, mod, city, company="Acme"):
        return mod.policy_mode_for(self.POLICIES, company, city), self.common.policy_address_for(self.POLICIES, company, city)

    def test_city_matching(self):
        cases = [
            ("Haifa", ("onsite", "2 Port St, Haifa")),                        # exact name
            ("Haifa Bay, Israel", ("remote", "9 Bay Rd, Haifa")),             # the most specific office wins
            ("Tel Aviv", ("hybrid", "5 Sea Rd, Tel Aviv-Yafo")),              # shorter than the only office it fits
            ("Ramat", ("onsite", "1 Main St, Petah Tikva")),                  # fits two offices: no guess
            ("Jerusalem", ("onsite", "7 Hill St, Jerusalem")),                # office without a mode: company default
            ("", ("onsite", "1 Main St, Petah Tikva")),                       # no city: company defaults
            ("Eilat", ("onsite", "1 Main St, Petah Tikva")),                  # no such office
        ]
        for city, want in cases:
            with self.subTest(city=city):
                self.assertEqual(self.mode_and_address(self.common, city), want)
                self.assertEqual(self.mode_and_address(self.tp, city), want)   # Triage gets the same answer
        self.assertEqual(self.mode_and_address(self.common, "Haifa", company="Nobody"), ("", None))

    def test_scripts_use_the_shared_copies(self):
        uses = {"triage_prefilter": ["parse_config", "place", "policy_mode_for", "refuse_inside_skill"],
                "fetch_careers": ["curl_fallback", "parse_config", "refuse_inside_skill"],
                "verify_companies": ["curl_fallback"]}
        for script, names in uses.items():
            mod = h.load(script)
            for name in names:
                with self.subTest(script=script, name=name):
                    self.assertEqual(getattr(mod, name).__module__, "_common", f"{script}.py defines its own {name}")

    def test_config_comment_after_one_space(self):
        cfg = self.tp.parse_config("city: Haifa # home\nmax_commute: 60 min  # door to door\n")
        self.assertEqual((cfg["city"], cfg["max_commute"]), ("Haifa", "60 min"))

    def test_curl_fallback(self):
        import urllib.request
        req = urllib.request.Request("https://example.com/api", data=b'{"q": 1}', method="POST",
                                     headers={"Accept": "application/json"})
        seen = {}
        def fake_run(cmd, **kw):
            seen["cmd"] = cmd
            return types.SimpleNamespace(returncode=0, stdout='{"ok": true}')
        self.common.shutil = types.SimpleNamespace(which=lambda name: "curl")
        self.common.subprocess = types.SimpleNamespace(run=fake_run)
        self.assertEqual(self.common.curl_fallback(req, 7), '{"ok": true}')
        cmd = seen["cmd"]
        self.assertEqual(cmd[-1], "https://example.com/api")
        self.assertIn("-4", cmd)
        self.assertEqual(cmd[cmd.index("--max-time") + 1], "7")
        self.assertEqual(cmd[cmd.index("--data-raw") + 1], '{"q": 1}')
        self.assertIn("Accept: application/json", cmd)
        self.common.subprocess = types.SimpleNamespace(run=lambda cmd, **kw: types.SimpleNamespace(returncode=6, stdout=""))
        self.assertIsNone(self.common.curl_fallback(req, 7))
        self.common.shutil = types.SimpleNamespace(which=lambda name: None)
        self.assertIsNone(self.common.curl_fallback(req, 7))


class LinkedIn:
    def __init__(self, block=False):
        self.block = block

    def __call__(self, method, path, q, body):
        if self.block:
            return 403, "text/html", "no"
        if path.endswith("/seeMoreJobPostings/search"):
            pages = {"0": card(2000000001, "Senior Engineer", "Acme &amp; Co", "Haifa, Israel")
                          + card(2000000002, "Old Role", "Beta", "Haifa, Israel"),
                     "10": card(2000000003, "Firmware Engineer", "Gamma", "Tel Aviv, Israel")}
            return 200, "text/html", pages.get(q.get("start", "0"), "")
        m = re.search(r"/jobPosting/(\d+)$", path)
        if m:
            jid = m.group(1)
            if jid == "2000000002":
                return 200, "text/html", detail("<p>Closed.</p>", closed=True)
            return 200, "text/html", detail(f"<p>Role {jid} builds systems software.</p><ul><li>C++</li><li>Linux</li></ul>")
        return 404, "text/html", ""


class CrawlTest(Tmp):
    def crawl(self, server, *extra):
        cp = no_sleep(h.load("crawl_postings"))
        return h.run_main(cp, ["--base", server.url, "--delay", "0", "--out", self.tmp, *extra])

    def test_crawl_saves_resumes_and_skips_closed(self):
        srv = LinkedIn()
        with h.MockServer(srv) as s:
            code, out, err = self.crawl(s, "--keywords", "Engineer", "--location", "Israel", "--jobage", "7", "--worktype", "hybrid")
            self.assertEqual(code, 0, err)
            saved = {r["id"]: r for r in postings_io.load(self.tmp)}
            self.assertEqual(sorted(saved), ["2000000001", "2000000003"])
            self.assertFalse([f for f in os.listdir(self.tmp) if f.endswith(".md")], "one postings.jsonl, no per-job files")
            with open(os.path.join(self.tmp, "crawl-state.json"), encoding="utf-8") as cf:
                state = json.load(cf)
            self.assertEqual((state["saved"], state["closed"]), (2, 1))
            search = [q for m, p, q, ua in s.requests if p.endswith("/search")][0]
            self.assertEqual((search["f_TPR"], search["f_WT"], search["keywords"]), ("r604800", "3", "Engineer"))
            self.assertTrue(all("job-kit" in ua for *_, ua in s.requests), "requests should say who is asking")
            p = h.load("triage_prefilter").finish(saved["2000000001"])
            self.assertEqual((p["id"], p["company"], p["mode"], p["source"]), ("2000000001", "Acme & Co", "Hybrid", "LinkedIn"))
            self.assertEqual(p["link"], "https://www.linkedin.com/jobs/view/2000000001/")
            self.assertIn("- C++", p["body"])
            n = len(s.requests)
            self.crawl(s, "--keywords", "Engineer", "--location", "Israel", "--jobage", "7", "--worktype", "hybrid")
            details = [p for m, p, q, ua in s.requests[n:] if "/jobPosting/" in p]
            self.assertEqual(details, [], "a rerun must not fetch postings already saved")

    def test_paused_job_without_apply_control_is_closed(self):
        parse = h.load("crawl_postings").parse_detail
        title = '<h2 class="top-card-layout__title">Engineer</h2>'
        apply = '<button data-tracking-control-name="public_jobs_apply-link-onsite">Apply</button>'
        self.assertTrue(parse(title + detail("<p>Paused.</p>"))["closed"])
        self.assertFalse(parse(title + apply + detail("<p>Open.</p>"))["closed"])

    def test_stops_when_blocked(self):
        with h.MockServer(LinkedIn(block=True)) as s:
            code, out, err = self.crawl(s, "--keywords", "x", "--location", "Israel")
            self.assertEqual(code, 0)
            self.assertIn("stopped: HTTP 403", out)
            self.assertEqual(len(s.requests), 1, "no retries after a bot check")

    def test_saved_searches(self):
        with h.MockServer(LinkedIn()) as s:
            code, out, err = self.crawl(s, "--config", CONFIG, "--search", "all", "--max-pages", "1")
            self.assertEqual(code, 0, err)
            self.assertIn("[swe-haifa]", out)
            self.assertIn("[net-israel]", out)
            self.assertTrue(os.path.exists(os.path.join(self.tmp, "crawl-state-swe-haifa.json")))
            geo = [q for m, p, q, ua in s.requests if p.endswith("/search") and "geoId" in q]
            self.assertEqual(geo[0]["geoId"], "101620260")

    def test_unknown_search_and_bad_args(self):
        cp = h.load("crawl_postings")
        self.assertNotEqual(h.run_main(cp, ["--config", CONFIG, "--search", "nope", "--out", self.tmp])[0], 0)
        self.assertNotEqual(h.run_main(cp, ["--keywords", "x", "--out", self.tmp])[0], 0)  # no location
        self.assertNotEqual(h.run_main(cp, ["--location", "Israel", "--out", os.path.join(h.SKILL, "x")])[0], 0)

    def test_list_searches_cli(self):
        r = subprocess.run([sys.executable, os.path.join(h.SCRIPTS, "crawl_postings.py"), "--config", CONFIG, "--list-searches"],
                           capture_output=True, text=True, encoding="utf-8", env=h.subprocess_env(), timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("swe-haifa: keywords=Software Engineer", r.stdout)

    def test_filters_from_url(self):
        cp = h.load("crawl_postings")
        a = types.SimpleNamespace(url="https://www.linkedin.com/jobs/search/?keywords=C%2B%2B&geoId=101620260&f_TPR=r86400&distance=25.0",
                                  keywords=None, location=None, geoid=None, jobage=None, worktype=None, distance=None)
        self.assertEqual(cp.filters(a), {"keywords": "C++", "geoId": "101620260", "distance": "25", "f_TPR": "r86400"})

    def test_prior_ids_and_location_prefilter(self):
        cp = no_sleep(h.load("crawl_postings"))
        postings_io = h.load("postings_io")
        jf = os.path.join(self.tmp, "jobs")
        os.makedirs(os.path.join(jf, "Triage", "_all", "postings"), exist_ok=True)
        postings_io.add(os.path.join(jf, "Triage", "_all", "postings"), {"id": "201", "title": "Old", "company": "A", "body": "x"})
        with open(os.path.join(jf, "Triage", "dismissed.json"), "w", encoding="utf-8") as f:
            json.dump({"202": {"reason": "Dismissed"}}, f)
        cfg = os.path.join(jf, "job-kit.config.md")
        with open(cfg, "w", encoding="utf-8") as f:
            f.write("city: Haifa\nnearby_cities: [Kiryat Ata]\ntrain_cities: [Tel Aviv]\ntarget_titles: [Senior Engineer]\n")

        self.assertEqual(cp.prior_known_ids(jf), {"201", "202"})
        keep_loc = cp.location_matcher(cfg)
        self.assertTrue(keep_loc("Tel Aviv-Yafo, Israel"))
        self.assertTrue(keep_loc("Haifa, Israel"))
        self.assertTrue(keep_loc("Center District, Israel"))
        self.assertTrue(keep_loc("תל אביב"))
        self.assertTrue(keep_loc("Israel (Remote)"))
        self.assertTrue(keep_loc("United States"))
        self.assertFalse(keep_loc("Eilat, Israel"))
        self.assertFalse(keep_loc("Raanana, Israel"))

        fetched = []
        def srv(method, path, q, body):
            if path.endswith("/seeMoreJobPostings/search"):
                return 200, "text/html", (
                    card("201", "Old", "Acme", "Tel Aviv")
                    + card("202", "Dismissed", "Acme", "Tel Aviv")
                    + card("203", "Far", "Acme", "Eilat, Israel")
                    + card("204", "Good", "Acme", "Tel Aviv-Yafo, Israel")
                ) if q.get("start", "0") == "0" else ""
            if "/jobPosting/" in path:
                jid = path.rsplit("/", 1)[-1]
                fetched.append(jid)
                return 200, "text/html", detail("C++ Linux systems role.")
            return 404, "text/html", ""

        out = os.path.join(jf, "Triage", "run1", "postings")
        with h.MockServer(srv) as s:
            code, stdout, err = h.run_main(cp, ["--base", s.url, "--delay", "0", "--config", cfg,
                                                "--keywords", "Engineer", "--location", "Israel", "--out", out])
        self.assertEqual(code, 0, err)
        self.assertEqual(fetched, ["204"], "should skip prior, dismissed, and far-city cards before fetching detail")
        self.assertIn("skipped_loc=1 (Eilat)", stdout, "should report how many cards and cities were skipped by location")

    def test_no_api_only_and_from_targets(self):
        def srv(method, path, q, body):
            if path.endswith("/seeMoreJobPostings/search"):
                return 200, "text/html", (
                    card("101", "Senior C++", "CyberArk", "Tel Aviv")
                    + card("102", "Senior C++", "NVIDIA", "Yokneam")
                ) if q.get("start", "0") == "0" else ""
            if path.endswith("/jobPosting/101"):
                return 200, "text/html", detail("Linux and networking C++ role at CyberArk.")
            if path.endswith("/jobPosting/102"):
                return 200, "text/html", detail("Should not be fetched.")
            return 404, "text/html", ""

        cfg = os.path.join(self.tmp, "cfg.txt")
        open(cfg, "w", encoding="utf-8").write("target_titles: [Senior C++ Engineer]\n")
        with h.MockServer(srv) as s:
            code, out, err = self.crawl(s, "--config", cfg, "--from-targets", "--no-api-only", "--max-pages", "1")
            self.assertEqual(code, 0, err)
            recs = postings_io.load(self.tmp)
            self.assertEqual([r["id"] for r in recs], ["101"])
            detail_paths = [p for _, p, _, _ in s.requests if "/jobPosting/" in p]
            self.assertEqual(detail_paths, ["/jobPosting/101"])


# ---------------------------------------------------------------- fetch_careers (patched API calls)

GREENHOUSE = {"jobs": [
    {"id": 11, "title": "Software Engineer", "location": {"name": "Haifa, Israel"}, "updated_at": "2026-01-10T00:00:00Z",
     "absolute_url": "https://boards.greenhouse.io/acme/jobs/11", "content": "<p>Build systems in C++ on Linux for our network products.</p>"},
    {"id": 12, "title": "Software Engineer", "location": {"name": "London, UK"}, "updated_at": "2026-01-10",
     "absolute_url": "https://boards.greenhouse.io/acme/jobs/12", "content": "<p>London role.</p>"},
    {"id": 13, "title": "Sales Manager", "location": {"name": "Haifa, Israel"}, "updated_at": "2026-01-10",
     "absolute_url": "https://boards.greenhouse.io/acme/jobs/13", "content": "<p>Sales.</p>"}]}
LEVER = [
    {"id": "abc", "text": "Firmware Engineer", "categories": {"location": "Tel Aviv"}, "workplaceType": "hybrid",
     "createdAt": 1767225600000, "hostedUrl": "https://jobs.lever.co/betalabs/abc",
     "descriptionPlain": "Write firmware for storage controllers in C, with a small team in Tel Aviv."},
    {"id": "def", "text": "Software Engineer", "categories": {"location": "Tel Aviv"}, "hostedUrl": "https://jobs.lever.co/betalabs/def",
     "descriptionPlain": "Not a firmware title, so the per-company keywords drop it."}]


class CareersTest(Tmp):
    def fake_get(self, url, timeout=30):
        self.urls.append(url)
        if "greenhouse.io/v1/boards/acme/jobs" in url:
            return json.dumps(GREENHOUSE)
        if "api.lever.co/v0/postings/betalabs" in url:
            return json.dumps(LEVER)
        if url == "https://careers.example.com/":
            return '<a href="https://boards.greenhouse.io/acme/jobs/11">jobs</a>'
        raise OSError("unexpected URL " + url)

    def setUp(self):
        super().setUp()
        self.urls = []
        self.fc = h.load("fetch_careers")
        self.fc.get = self.fake_get
        self.fc.post_json = lambda url, body, timeout=30: self.fail("unexpected POST " + url)

    def test_fetch_filters_and_saves(self):
        code, out, err = h.run_main(self.fc, ["--config", CONFIG, "--out", self.tmp])
        self.assertEqual(code, 0, err)
        saved = {r["id"]: r for r in postings_io.load(self.tmp)}
        self.assertEqual(sorted(saved), ["gh-11", "lv-abc"])
        p = h.load("triage_prefilter").finish(saved["gh-11"])
        self.assertEqual((p["id"], p["source"], p["link"]), ("gh-11", "greenhouse careers page", "https://boards.greenhouse.io/acme/jobs/11"))
        self.assertIn("C++ on Linux", p["body"])
        lv = h.load("triage_prefilter").finish(saved["lv-abc"])
        self.assertEqual((lv["mode"], lv["posted"]), ("Hybrid", "2026-01-01"))
        code, out, _ = h.run_main(self.fc, ["--config", CONFIG, "--out", self.tmp])
        self.assertIn("total new postings: 0", out)

    def test_reports_titles_dropped_by_the_filter(self):
        code, out, err = h.run_main(self.fc, ["--config", CONFIG, "--out", self.tmp])
        self.assertEqual(code, 0, err)
        self.assertIn("dropped by title: 2", out)
        with open(os.path.join(self.tmp, "title-filtered.txt"), encoding="utf-8") as f:
            listed = [line.split("\t")[1] for line in f.read().splitlines()]
        self.assertEqual(sorted(listed), ["Sales Manager", "Software Engineer"])  # the London role is out by place, not by title
        self.assertEqual(sorted(r["id"] for r in postings_io.load(self.tmp)), ["gh-11", "lv-abc"])

    def test_one_company(self):
        h.run_main(self.fc, ["--config", CONFIG, "--company", "beta labs", "--out", self.tmp])
        self.assertEqual([r["id"] for r in postings_io.load(self.tmp)], ["lv-abc"])
        self.assertFalse(any("greenhouse" in u for u in self.urls))

    def test_detect(self):
        code, out, _ = h.run_main(self.fc, ["--detect", "https://careers.example.com/"])
        self.assertIn("ats: greenhouse", out)
        self.assertIn("id: acme", out)

    def test_refuses_skill_folder(self):
        self.assertNotEqual(h.run_main(self.fc, ["--config", CONFIG, "--out", os.path.join(h.SKILL, "x")])[0], 0)


# ---------------------------------------------------------------- migrate_match_names

class MigrateMatchNamesTest(Tmp):
    RUN = os.path.join("Triage", "Search - 2026-01-01")

    def put(self, data, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))

    def text(self, *parts):
        with open(os.path.join(self.tmp, *parts), encoding="utf-8") as f:
            return f.read()

    def zips(self):
        return [n for n in os.listdir(self.tmp) if n.endswith(".zip")]

    def setUp(self):
        super().setUp()
        def row(i, status, reasons=()):
            return {"id": i, "title": "Engineer", "company": "Acme " + i, "location": "Haifa", "mode": "", "posted": "", "source": "",
                    "link": "https://example.com/Skip/" + i, "years": "", "level": "ok", "location_check": "ok", "commute": "near",
                    "required": 1, "matched": 1, "gaps": [], "status": status, "reasons": list(reasons), "hints": []}
        self.put({"read": 5, "rows": [row("1", "review"), row("2", "review"), row("3", "skip-hint"), row("4", "review"),
                                      row("5", "seen-skip", ["previously Skip in X: far"])]}, self.RUN, "prefilter.json")
        self.put({"1": {"verdict": "Apply", "reason": "fit"}, "2": {"verdict": "Apply-Pending", "reason": "ask"},
                  "3": {"verdict": "Maybe", "reason": "Skip if onsite"}, "4": {"verdict": "Skip", "reason": "far"}}, self.RUN, "verdicts.json")
        self.put("**1 Apply**, **2 Maybe**\n| 1 | **Apply-Pending** | https://example.com/Skip/1 |\n| 2 | Skip | [Apply](https://example.com/a)\nApply to it before May. previously Apply in X\n",
                 "Triage", "Triage - Search - 2026-01-01.md")
        self.put("Counts: 0 Apply / 1 Skip\n### Previously Skipped (`seen-skip`)\n- **Seen-skip:** 2, 3 skip hints\n", self.RUN, "Triage - Search.md")
        self.put({"version": 1, "applications": [{"id": "a", "company": "Acme", "role": "Engineer", "status": "applied", "notes": "Maybe call",
                                                  "triage": {"verdict": "Apply-Pending", "reason": "ask"}}]}, "Applications", "applications.json")

    def test_converts_everything_and_keeps_a_backup(self):
        mod = h.load("migrate_match_names")
        code, out, err = h.run_main(mod, ["--jobs-folder", self.tmp, "--dry-run"])
        self.assertIn("5 files to change", out, err)
        self.assertEqual(self.zips(), [])
        code, out, err = h.run_main(mod, ["--jobs-folder", self.tmp])
        self.assertEqual(code, 0, err)
        ver = json.loads(self.text(self.RUN, "verdicts.json"))
        self.assertEqual([(v["verdict"], v.get("check_days")) for v in ver.values()],
                         [("High", None), ("High", True), ("Medium", None), ("Low", None)])
        rows = json.loads(self.text(self.RUN, "prefilter.json"))["rows"]
        self.assertEqual([r["status"] for r in rows], ["review", "review", "low-hint", "review", "seen-low"])
        self.assertEqual((rows[4]["reasons"], rows[0]["link"]), (["previously Low in X: far"], "https://example.com/Skip/1"))
        app = json.loads(self.text("Applications", "applications.json"))["applications"][0]
        self.assertEqual((app["triage"]["verdict"], app["triage"]["check_days"], app["notes"]), ("High", True, "Maybe call"))
        self.assertEqual(self.text("Triage", "Triage - Search - 2026-01-01.md"),
                         "**1 High**, **2 Medium**\n| 1 | **High \u00b7 check days** | https://example.com/Skip/1 |\n| 2 | Low | [Apply](https://example.com/a)\nApply to it before May. previously High in X\n")
        self.assertEqual(self.text(self.RUN, "Triage - Search.md"),
                         "Counts: 0 High / 1 Low\n### Previously Low (`seen-low`)\n- **Seen-low:** 2, 3 low hints\n")
        self.assertIn('"days": true', self.text(self.RUN, "jobs.html"))
        self.assertIn('"High"', self.text("Applications", "applications.html"))
        with zipfile.ZipFile(os.path.join(self.tmp, self.zips()[0])) as z:
            self.assertEqual(json.loads(z.read("Triage/Search - 2026-01-01/verdicts.json"))["1"]["verdict"], "Apply")
        self.assertIn("0 files to change", h.run_main(mod, ["--jobs-folder", self.tmp])[1])
        self.assertEqual(len(self.zips()), 1)

    def test_upgrade_from_an_old_version_in_the_documented_order(self):
        """SKILL.md section 8 on a folder that has every old format at once."""
        unranked, posts = os.path.join("Triage", "Old - 2026-01-02"), os.path.join(self.tmp, self.RUN, "postings")
        row = json.loads(self.text(self.RUN, "prefilter.json"))["rows"][0]
        self.put({"read": 1, "rows": [dict(row, id="9", company="Other")]}, unranked, "prefilter.json")
        for run in (self.RUN, unranked):
            self.put("<html>old page</html>", run, "shortlist.html")
        self.put("# Engineer\n\n- Company: Acme 1\n- Location: Haifa\n- Job ID: 1\n\nBuild things.\n", self.RUN, "postings", "Acme - 1.md")
        apps = json.loads(self.text("Applications", "applications.json"))
        apps["applications"][0]["triage"]["page"] = "Triage/Search - 2026-01-01/shortlist.html"
        self.put(apps, "Applications", "applications.json")
        index = h.load("build_index")

        code, out, err = h.run_main(index, ["--jobs-folder", self.tmp])
        self.assertNotEqual(code, 0)
        self.assertIn("migrate_match_names.py", str(code) + out + err)

        code, out, err = h.run_main(h.load("migrate_match_names"), ["--jobs-folder", self.tmp])
        self.assertEqual(code, 0, err)
        for run in (self.RUN, unranked):
            self.assertNotIn("old page", self.text(run, "jobs.html"))
            os.remove(os.path.join(self.tmp, run, "shortlist.html"))
        code, out, err = h.run_main(index, ["--jobs-folder", self.tmp])
        self.assertIn(code, (0, None), err)
        code, out, err = h.run_main(h.load("postings_io"), ["convert", "--folder", posts])
        self.assertIn("converted 1 postings", out, err)

        for parts in ((self.RUN, "verdicts.json"), (self.RUN, "prefilter.json"), (self.RUN, "jobs.html"), (unranked, "jobs.html"),
                      ("Triage", "_all", "jobs.html"), ("Triage", "_all", "verdicts.json"), ("Applications", "applications.html"), ("index.html",)):
            with self.subTest(file="/".join(parts)):
                self.assertNotRegex(self.text(*parts), r'Apply-Pending|skip-hint|seen-skip|"(?:Apply|Maybe|Skip)"')

    def test_old_results_stop_the_page_build(self):
        run = os.path.join(self.tmp, self.RUN)
        code, out, err = h.run_main(h.load("build_results_page"), ["--prefilter", os.path.join(run, "prefilter.json"),
                                    "--verdicts", os.path.join(run, "verdicts.json"), "--out", os.path.join(run, "jobs.html")])
        self.assertNotEqual(code, 0)
        self.assertIn("migrate_match_names.py", str(code) + out + err)


# ---------------------------------------------------------------- recheck_open

class RecheckTest(Tmp):
    TITLE = '<h2 class="top-card-layout__title">Engineer</h2>'
    APPLY = '<a data-tracking-control-name="public_jobs_apply-link-onsite">Apply</a>'

    def setUp(self):
        super().setUp()
        self.rc = h.load("recheck_open")
        self.fc, self.cp = self.rc.fetch_careers, no_sleep(self.rc.crawl_postings)
        self.rc.time = self.cp.time
        self.saved = (self.fc.get, self.fc.catalog_companies)
        self.fc.catalog_companies = lambda jobs_folder=None: []

    def tearDown(self):
        self.fc.get, self.fc.catalog_companies = self.saved
        super().tearDown()

    def run_folder(self, name, verdicts, company="Acme"):
        d = os.path.join(self.tmp, "Triage", name)
        os.makedirs(d)
        rows = [{"id": i, "title": f"Job {i}", "company": company, "link": f"https://example.com/{i}"} for i in verdicts]
        with open(os.path.join(d, "prefilter.json"), "w", encoding="utf-8") as f:
            json.dump({"rows": rows}, f)
        with open(os.path.join(d, "verdicts.json"), "w", encoding="utf-8") as f:
            json.dump({i: {"verdict": v} for i, v in verdicts.items()}, f)

    def hidden(self):
        p = os.path.join(self.tmp, "Triage", "dismissed.json")
        return json.loads(h.read(p)) if os.path.exists(p) else {}

    def recheck(self, **kw):
        self.rc.maybe_rebuild_index = lambda folder: None
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.rc.recheck(self.tmp, **kw)
        return out.getvalue()

    def test_only_open_verdicts_that_are_not_tracked_or_hidden(self):
        self.run_folder("A - 2026-01-01", {"1": "Medium", "2": "High", "3": "Low", "4": "Medium", "5": "High"})
        self.run_folder("B - 2026-01-02", {"2": "Low"})  # the newest verdict wins
        with open(os.path.join(self.tmp, "Triage", "dismissed.json"), "w", encoding="utf-8") as f:
            json.dump({"4": {"reason": "Dismissed by user"}}, f)
        os.makedirs(os.path.join(self.tmp, "Applications"))
        with open(os.path.join(self.tmp, "Applications", "applications.json"), "w", encoding="utf-8") as f:
            json.dump({"applications": [{"job_id": "5", "status": "applied"}]}, f)
        self.assertEqual([r["id"] for r in self.rc.shortlisted(self.tmp)], ["1"])

    def test_linkedin_hides_closed_and_removed_only(self):
        self.run_folder("A - 2026-01-01", {"1": "Medium", "2": "High", "3": "Medium", "4": "Medium"})
        pages = {"1": self.TITLE + self.APPLY, "2": self.TITLE, "4": "<p>unexpected page</p>"}
        handler = lambda m, path, q, b: (200, "text/html", pages[path[-1]]) if path[-1] in pages else (404, "text/html", "")
        with h.MockServer(handler) as s:
            out = self.recheck(source="linkedin", base=s.url)
        self.assertEqual(sorted(self.hidden()), ["2", "3"])
        self.assertTrue(self.hidden()["2"]["reason"].startswith("Closed"))
        self.assertIn("4 shortlisted, 3 checked, 2 closed", out)

    def test_nothing_is_hidden_when_every_posting_looks_closed(self):
        self.run_folder("A - 2026-01-01", {str(i): "Medium" for i in range(5)})
        with h.MockServer(lambda m, path, q, b: (200, "text/html", self.TITLE)) as s:
            out = self.recheck(source="linkedin", base=s.url)
        self.assertEqual(self.hidden(), {})
        self.assertIn("nothing was hidden", out)

    def test_careers_hides_unlisted_but_not_on_failure_or_empty_listing(self):
        self.run_folder("A - 2026-01-01", {"gh-11": "Medium", "gh-99": "Medium"})
        self.run_folder("B - 2026-01-01", {"lv-x": "Medium"}, "Beta Labs")
        self.run_folder("C - 2026-01-01", {"ab-x": "Medium"}, "Unknown Co")

        def failing(url, timeout=30, accept=""):
            raise OSError("down")
        self.fc.get = failing
        self.recheck(source="careers", config=CONFIG)
        self.assertEqual(self.hidden(), {})
        self.fc.get = lambda url, timeout=30, accept="": "[]" if "lever" in url else json.dumps(GREENHOUSE)
        out = self.recheck(source="careers", config=CONFIG)
        self.assertEqual(list(self.hidden()), ["gh-99"])
        self.assertIn("Unknown Co", out)

    def test_workday_posting(self):
        company = {"name": "Acme", "id": "acme.wd5", "token": "Site"}
        link = "https://acme.wd5.myworkdayjobs.com/Site/job/Israel/Engineer_JR1"

        def gone(url, timeout=30, accept=""):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        self.fc.get = gone
        self.assertTrue(self.rc._workday_closed(company, link))
        urls = []
        self.fc.get = lambda url, timeout=30, accept="": urls.append(url) or '{"jobPostingInfo": {"canApply": true, "posted": true}}'
        self.assertFalse(self.rc._workday_closed(company, link))
        self.assertEqual(urls, ["https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/Site/job/Israel/Engineer_JR1"])

    def test_linkedin_search_flag(self):
        self.run_folder("A - 2026-01-01", {"7": "Medium", "8": "Medium"})
        config = os.path.join(self.tmp, "job-kit.config.md")
        with open(config, "w", encoding="utf-8") as f:
            f.write("name: Test Person\n")
        pages = {"7": self.TITLE + self.APPLY, "8": self.TITLE}

        def site(m, path, q, b):
            return 200, "text/html", pages.get(path[-1], "") if "/jobPosting/" in path else ""
        args = ["--keywords", "x", "--location", "y", "--delay", "0", "--config", config, "--out", os.path.join(self.tmp, "out")]
        with h.MockServer(site) as s:
            h.run_main(h.load("crawl_postings"), ["--base", s.url, *args])
            self.assertEqual(self.hidden(), {}, "no recheck without the flag")
            code, out, err = h.run_main(h.load("crawl_postings"), ["--base", s.url, "--recheck", *args])
        self.assertEqual((code, list(self.hidden())), (0, ["8"]), out + err)
        with h.MockServer(LinkedIn(block=True)) as s:
            out = h.run_main(h.load("crawl_postings"), ["--base", s.url, "--recheck", *args[:-1], os.path.join(self.tmp, "out2")])[1]
        self.assertIn("recheck not run", out)

    def test_flag_needs_config(self):
        for name in ("crawl_postings", "fetch_careers"):
            args = ["--recheck", "--out", self.tmp] + (["--from-catalog"] if name == "fetch_careers" else ["--keywords", "x", "--location", "y"])
            self.assertNotEqual(h.run_main(h.load(name), args)[0], 0)


# ---------------------------------------------------------------- office_distance (mock OpenStreetMap)

class OSM:
    def __init__(self, router_ok=True):
        self.router_ok = router_ok

    def __call__(self, method, path, q, body):
        if path == "/search":
            if "Nowhere" in q.get("q", ""):
                return 200, "application/json", "[]"
            return 200, "application/json", json.dumps([{"lat": "32.8225", "lon": "34.9975", "display_name": "Office, Haifa"}])
        if path == "/bad":
            return 500, "text/plain", "down"
        if path == "/interpreter":
            return 200, "application/json", json.dumps({"elements": [
                {"lat": 32.8226, "lon": 35.0, "tags": {"name:en": "Mock Central", "railway": "station"}},
                {"lat": 32.8224, "lon": 34.9976, "tags": {"name": "Mock Subway", "railway": "station", "station": "subway"}}]})
        if path.startswith("/route/v1/foot/"):
            if not self.router_ok:
                return 503, "text/plain", "busy"
            return 200, "application/json", json.dumps({"routes": [{"distance": 640.4, "duration": 480}]})
        return 404, "text/plain", ""


class OfficeTest(Tmp):
    def run_od(self, s, *args):
        od = no_sleep(h.load("office_distance"))
        return h.run_main(od, ["--nominatim", s.url, "--overpass", f"{s.url}/bad,{s.url}/interpreter", "--router", s.url, *args])

    def test_single_office(self):
        with h.MockServer(OSM()) as s:
            code, out, err = self.run_od(s, "--company", "Acme", "--city", "Haifa")
            self.assertEqual(code, 0, err)
            r = json.loads(out)
            self.assertEqual(r["status"], "ok", r)
            self.assertNotEqual(r["station"], "Mock Subway", "light rail and subway do not count")
            self.assertEqual((r["walk_m"], r["walk_min"], r["method"]), (640, 8, "walking route"))
            sent = [q.get("q") for m, p, q, ua in s.requests if p == "/search"]
            self.assertEqual(sent, ["Acme, Haifa"], "only the company and city may be sent")

    def test_router_down_falls_back(self):
        with h.MockServer(OSM(router_ok=False)) as s:
            r = json.loads(self.run_od(s, "--company", "Acme", "--city", "Haifa")[1])
            self.assertEqual(r["status"], "ok")
            self.assertTrue(r["method"].startswith("straight line"))

    def test_not_found(self):
        with h.MockServer(OSM()) as s:
            r = json.loads(self.run_od(s, "--company", "Nowhere", "--city", "Haifa")[1])
            self.assertTrue(r["status"].startswith("office not found"))

    def test_batch_writes_office_into_verdicts(self):
        pf = {"read": 2, "duplicates_dropped": 0, "rows": [
            {"id": "1", "company": "Acme", "location": "Tel Aviv District, Israel", "commute": "train"},
            {"id": "2", "company": "Beta", "location": "Tel Aviv, Israel", "commute": "train"}]}
        ver = {"1": {"verdict": "High", "reason": "fit"}, "2": {"verdict": "Low", "reason": "no"}}
        paths = {n: os.path.join(self.tmp, n + ".json") for n in ("prefilter", "verdicts", "addresses")}
        json.dump(pf, open(paths["prefilter"], "w"))
        json.dump(ver, open(paths["verdicts"], "w"))
        json.dump({"1": "1 Example Street, Tel Aviv"}, open(paths["addresses"], "w"))
        with h.MockServer(OSM()) as s:
            code, out, err = self.run_od(s, "--prefilter", paths["prefilter"], "--verdicts", paths["verdicts"], "--addresses", paths["addresses"])
            self.assertEqual(code, 0, err)
            sent = [q.get("q") for m, p, q, ua in s.requests if p == "/search"]
        v = json.load(open(paths["verdicts"]))
        self.assertEqual(v["1"]["office"]["source"], "address given")
        self.assertEqual(v["1"]["office"]["status"], "ok")
        self.assertNotIn("office", v["2"], "only High and Medium rows are looked up")
        self.assertEqual(sent, ["1 Example Street, Tel Aviv"])
        self.assertIn("checked 1 postings", out)


# ---------------------------------------------------------------- rail scripts

class RailTest(Tmp):
    def test_reach_cli(self):
        r = subprocess.run([sys.executable, os.path.join(h.SCRIPTS, "rail_reach.py"), "--home", "Haifa", "--exclude", "Kiryat Motzkin"],
                           capture_output=True, text=True, encoding="utf-8", env=h.subprocess_env(), timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Tel Aviv:", r.stdout)
        self.assertNotIn("Kiryat Motzkin:", r.stdout)
        self.assertNotIn("Haifa:", r.stdout)

    def test_reach_unknown_city(self):
        r = subprocess.run([sys.executable, os.path.join(h.SCRIPTS, "rail_reach.py"), "--home", "Atlantis"],
                           capture_output=True, text=True, encoding="utf-8", env=h.subprocess_env(), timeout=60)
        self.assertNotEqual(r.returncode, 0)

    def test_stations_roundtrip(self):
        """rail_stations.py writes coordinates that office_distance.py and rail_reach.py read back."""
        data = os.path.join(self.tmp, "israel-rail.md")
        shutil.copy(os.path.join(h.DATA, "israel-rail.md"), data)
        rs = h.load("rail_stations")
        calls = []
        rs.find = lambda name, city: calls.append(name) or (31.5 + len(calls) / 1000, 34.8, "mock")
        code, out, err = h.run_main(rs, ["--data", data, "--force"])
        self.assertEqual(code, 0, err)
        n = len(calls)
        self.assertGreater(n, 20)
        od = h.load("office_distance")
        self.assertEqual(len(od.data_stations(data)), n)
        rr = h.load("rail_reach")
        self.assertEqual(rr.load(data), rr.load(os.path.join(h.DATA, "israel-rail.md")))
        rs.find = lambda name, city: self.fail("stations with coordinates must not be looked up again")
        self.assertEqual(h.run_main(rs, ["--data", data])[0], 0)


# ---------------------------------------------------------------- postings_io (the shared postings store)

class PostingsIOTest(Tmp):
    def cli(self, *args, stdin=""):
        return subprocess.run([sys.executable, os.path.join(h.SCRIPTS, "postings_io.py"), *args], input=stdin,
                              capture_output=True, text=True, encoding="utf-8", env=h.subprocess_env(), timeout=60)

    def add_cli(self, jid, body="A full description of the role, long enough to read."):
        return self.cli("add", "--folder", self.tmp, "--id", jid, "--title", "Engineer", "--company", "Acme",
                        "--location", "Haifa, Israel", "--link", f"https://example.com/jobs/{jid}", "--body-file", "-", stdin=body)

    def test_add_then_skip_known_id(self):
        r = self.add_cli("cm-1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("saved cm-1", r.stdout)
        r = self.add_cli("cm-1", body="a second copy")
        self.assertIn("already saved", r.stdout)
        recs = postings_io.load(self.tmp)
        self.assertEqual([x["id"] for x in recs], ["cm-1"])
        self.assertEqual(recs[0]["body"], "A full description of the role, long enough to read.")
        self.assertEqual(recs[0]["file"], "postings.jsonl")

    def test_torn_last_line(self):
        """A run that died mid-write leaves half a line: it is skipped, and the next add still saves."""
        self.add_cli("cm-1")
        with open(os.path.join(self.tmp, "postings.jsonl"), "a", encoding="utf-8") as f:
            f.write('{"id": "cm-2", "title": "Half wri')
        r = self.add_cli("cm-3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x["id"] for x in postings_io.load(self.tmp)], ["cm-1", "cm-3"])
        r = self.cli("list", "--folder", self.tmp)
        self.assertIn("not valid JSON", r.stderr)
        self.assertIn("2 postings", r.stdout)

    def test_add_needs_id_and_title(self):
        with self.assertRaises(ValueError):
            postings_io.add(self.tmp, {"id": "x", "title": ""})

    def test_unicode_and_newlines_survive(self):
        body = "\u05de\u05e9\u05e8\u05d4 \u05d1\u05d7\u05d9\u05e4\u05d4\nline two\n- C++"
        postings_io.add(self.tmp, {"id": "x1", "title": "\u05de\u05d4\u05e0\u05d3\u05e1", "body": body})
        self.assertEqual(postings_io.load(self.tmp)[0]["body"], body)
        with open(os.path.join(self.tmp, "postings.jsonl"), encoding="utf-8") as f:
            self.assertEqual(len(f.read().splitlines()), 1, "one job, one line")

    def test_convert_old_md_folder(self):
        for fn, body in [
            ("Acme - 101.md", "# Senior C++\nCompany: Acme\nLocation: Haifa\nWork mode: Hybrid\nPosted: 2026-01-01\nLink: https://example.com/101\nJob ID: 101\n\nC++ role\n"),
            ("Beta - 102.md", "# Linux Engineer\nCompany: Beta\nLocation: Tel Aviv\nWork mode: Remote\nPosted: 2026-01-02\nLink: https://example.com/102\nJob ID: 102\n\nLinux role\n"),
        ]:
            with open(os.path.join(self.tmp, fn), "w", encoding="utf-8") as f:
                f.write(body)
        old = postings_io.load(self.tmp)
        r = self.cli("convert", "--folder", self.tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        new = postings_io._jsonl_records(self.tmp)
        ids = [x["id"] for x in new]
        self.assertEqual(sorted(set(ids)), sorted({x["id"] for x in old}))
        self.assertEqual(len(ids), len(set(ids)), "convert wrote the same job twice")
        first = {}
        for x in old:
            first.setdefault(x["id"], x)
        for x in new:
            self.assertEqual({k: x[k] for k in postings_io.FIELDS}, {k: first[x["id"]][k] for k in postings_io.FIELDS})
        r = self.cli("convert", "--folder", self.tmp)
        self.assertIn("converted 0", r.stdout)
        self.assertEqual(postings_io.known_ids(self.tmp), set(ids))

    def test_prefilter_reads_jsonl(self):
        for jid in ("cm-1", "cm-2"):
            postings_io.add(self.tmp, {"id": jid, "title": "Senior Software Engineer", "company": "Acme " + jid,
                                       "location": "Haifa, Israel", "mode": "Hybrid 2 days", "link": f"https://example.com/{jid}",
                                       "body": "Requirements\n- 5+ years of C++ on Linux\n- Python for tooling and tests"})
        out = os.path.join(self.tmp, "out")
        code, _, err = h.run_main(h.load("triage_prefilter"), ["--postings", self.tmp, "--config", CONFIG, "--master", MASTER, "--out", out])
        self.assertEqual(code, 0, err)
        pf = json.load(open(os.path.join(out, "prefilter.json"), encoding="utf-8"))
        self.assertEqual(sorted(r["id"] for r in pf["rows"]), ["cm-1", "cm-2"])

    def test_years_boilerplate_ignored(self):
        tp = h.load("triage_prefilter")
        body = (
            "About Us\nFor over 25+ years of innovation we built systems.\n\n"
            "Requirements\n- 5+ years of C++ experience on Linux\n"
        )
        self.assertEqual(tp.years_asked(body), (5, 5))

    def test_delta_triage_and_company_policies(self):
        jobs_dir = os.path.join(self.tmp, "jobs")
        old_run = os.path.join(jobs_dir, "Triage", "prev - 2026-01-01")
        os.makedirs(old_run, exist_ok=True)
        with open(os.path.join(old_run, "verdicts.json"), "w", encoding="utf-8") as f:
            json.dump({"cm-1": {"verdict": "Low", "reason": "wrong domain"}}, f)
        with open(os.path.join(jobs_dir, "company_policies.json"), "w", encoding="utf-8") as f:
            json.dump({"Acme cm-2": {"default_mode": "Hybrid, 2 days"}}, f)
        postings_io.add(self.tmp, {"id": "cm-1", "title": "Senior Software Engineer", "company": "Acme cm-1",
                                   "location": "Haifa, Israel", "mode": "Hybrid 2 days", "link": "https://example.com/1",
                                   "body": "Requirements\n- 5+ years of C++ on Linux networking and embedded systems development"})
        postings_io.add(self.tmp, {"id": "cm-2", "title": "Senior Software Engineer", "company": "Acme cm-2",
                                   "location": "Haifa, Israel", "mode": "", "link": "https://example.com/2",
                                   "body": "Requirements\n- 5+ years of C++ on Linux networking and embedded systems development"})
        out = os.path.join(jobs_dir, "Triage", "new - 2026-01-02")
        code, _, err = h.run_main(h.load("triage_prefilter"), [
            "--postings", self.tmp, "--config", CONFIG, "--master", MASTER, "--jobs-folder", jobs_dir, "--out", out
        ])
        self.assertEqual(code, 0, err)
        rows = {r["id"]: r for r in json.load(open(os.path.join(out, "prefilter.json"), encoding="utf-8"))["rows"]}
        self.assertEqual(rows["cm-1"]["status"], "seen-low")
        self.assertIn("(cached)", rows["cm-2"]["mode"])

    def test_render_and_check_helpers(self):
        rc = h.load("render_and_check")
        issues = rc.check_text_content("Engineer with [N] years, passionate about Linux.", rc.DEFAULT_BANNED)
        self.assertTrue(any("[N]" in i for i in issues))
        self.assertTrue(any("passionate" in i for i in issues))
        banned, limit = rc.parse_banned_from_config(CONFIG)
        self.assertIsInstance(banned, list)
        self.assertIn(limit, (None, 1))

    def test_render_and_check_polish_warnings(self):
        rc = h.load("render_and_check")
        self.assertEqual(rc.check_polish(""), [])
        self.assertEqual(rc.check_polish(None), [])
        page = "\n".join([
            "                Dana Example",
            "    dana@example.com | Springfield | linkedin.com/in/dana-example",
            "Experience",
            "Example Corp | Jan 2020 - Present",
            "   Billing service: rebuilt the invoice pipeline in Go and moved nightly batch jobs to an event queue,",
            "   cutting the close from five days to two.",
            "   Reporting: added per-region revenue dashboards used by the finance team every week for planning",
            "   and forecasts.",
            "   Short bullet.",
            "Skills",
        ])
        warnings = rc.check_polish(page)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("and forecasts.", warnings[0])
        # A two-word item after a short header line is a list item, not a wrap.
        self.assertEqual(rc.check_polish("Skills\nGo, SQL.\n"), [])
        hashed = rc.check_polish("contact | linkedin.com/in/dana-example-1a2b3c4d")
        self.assertEqual(len(hashed), 1)
        self.assertIn("default LinkedIn", hashed[0])
        self.assertEqual(rc.check_polish("linkedin.com/in/dana-example"), [])
        self.assertEqual(rc.check_polish("linkedin.com/in/example-decade"), [])  # hex letters, no digit

    def test_import_linkedin_zip(self):
        import zipfile
        il = h.load("import_linkedin")
        zp = os.path.join(self.tmp, "export.zip")
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("Company Follows.csv", "Organization\nAcme Corp\nBeta Labs\n")
            z.writestr("Profile.csv", "Headline,Summary\nSenior Engineer,C++ and Linux\n")
            z.writestr("Skills.csv", "Name\nC++\nRust\n")
        rep = il.build_report(zp, CONFIG, MASTER, do_detect=False)
        self.assertIn("Followed companies:** 2", rep)
        self.assertIn("Rust", rep)

    def test_build_index_combined_and_sort(self):
        from pathlib import Path
        bi = h.load("build_index")
        self.assertGreater(bi._run_sort_key(Path("A - 2026-02-01")), bi._run_sort_key(Path("Z - 2026-01-01")))
        jobs_dir = os.path.join(self.tmp, "jobs_hub")
        for run, jid, company, title in [
            ("Saved - 2026-01-01", "111", "Acme", "C++ Engineer"),
            ("Careers - 2026-01-02", "gh-111", "Acme", "C++ Engineer"),
            ("Careers - 2026-01-02", "gh-222", "Beta", "Network Engineer"),
        ]:
            rdir = os.path.join(jobs_dir, "Triage", run)
            os.makedirs(os.path.join(rdir, "postings"), exist_ok=True)
            postings_io.add(os.path.join(rdir, "postings"), {"id": jid, "title": title, "company": company,
                                                              "location": "Tel Aviv", "mode": "Hybrid",
                                                              "link": f"https://example.com/{jid}", "body": f"Body for {jid}"})
            with open(os.path.join(rdir, "prefilter.json"), "w", encoding="utf-8") as f:
                json.dump({"read": 1, "rows": [{"id": jid, "title": title, "company": company, "location": "Tel Aviv",
                                                "mode": "Hybrid", "link": f"https://example.com/{jid}", "years": "5+",
                                                "level": "ok", "matched": 3, "required": 4, "commute": "train",
                                                "status": "review", "reasons": [], "hints": []}]}, f)
            with open(os.path.join(rdir, "verdicts.json"), "w", encoding="utf-8") as f:
                json.dump({jid: {"verdict": "Medium", "reason": f"reason {jid}"}}, f)
            with open(os.path.join(rdir, "jobs.html"), "w", encoding="utf-8") as f:
                f.write("<html></html>")
        code, _, err = h.run_main(bi, ["--jobs-folder", jobs_dir])
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isfile(os.path.join(jobs_dir, "index.html")))
        sl = h.read(os.path.join(jobs_dir, "Triage", "_all", "jobs.html"))
        _, data = h.page_data(sl)
        self.assertEqual(len(data["rows"]), 2, "cross-source duplicate should be merged")

    def test_build_index_prep_pages(self):
        bi = h.load("build_index")
        jobs_dir = os.path.join(self.tmp, "jobs_prep")
        os.makedirs(jobs_dir)
        code, _, err = h.run_main(bi, ["--jobs-folder", jobs_dir])
        self.assertEqual(code, 0, err)
        from pathlib import Path
        self.assertEqual(bi.gather_prep(Path(jobs_dir)), [])
        for rel, body in [
            ("Prep/practice.html", "<title>Coding practice</title>"),
            ("Acme/Interview Prep - Acme.html", "<title>Acme plan</title>"),
            ("Acme/acme_company_profile.html", "<p>no title</p>"),
            ("Beta/Beta_Interview_Plan.md", "# Beta plan\n"),
            ("Beta/Debrief - Technical 1 - 2026-12-29.md", "# Beta — Technical 1 Debrief\n"),
            ("Acme/Handoff - Acme Prep.md", "# handoff"),
            ("Acme/Acme - Job Posting.md", "# posting"),
            ("Acme/Sent/Interview Prep - old.html", "<title>old</title>"),
            ("Triage/prep.html", "<title>not prep</title>"),
        ]:
            path = os.path.join(jobs_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
        items = bi.gather_prep(Path(jobs_dir))
        self.assertEqual([(i["group"], i["label"]) for i in items], [
            ("Shared", "Coding practice"), ("Acme", "acme_company_profile"),
            ("Acme", "Acme plan"), ("Beta", "Beta plan"), ("Beta", "Beta — Technical 1 Debrief"),
        ])

    def test_build_index_read_text_safe_no_default_truncation(self):
        from pathlib import Path
        bi = h.load("build_index")
        big = os.path.join(self.tmp, "big_report.md")
        content = "x" * 130000 + "END_MARKER"
        with open(big, "w", encoding="utf-8") as f:
            f.write(content)
        got = bi.read_text_safe(Path(big))
        self.assertEqual(len(got), len(content))
        self.assertTrue(got.endswith("END_MARKER"))
        self.assertEqual(len(bi.read_text_safe(Path(big), limit=100)), 100)

    def test_build_index_prep_sections_and_short_labels(self):
        from pathlib import Path
        bi = h.load("build_index")
        jobs_dir = os.path.join(self.tmp, "jobs_prep_sections")
        os.makedirs(os.path.join(jobs_dir, "Applications"), exist_ok=True)
        with open(os.path.join(jobs_dir, "Applications", "applications.json"), "w", encoding="utf-8") as f:
            json.dump({"applications": [
                {"company": "Acme", "status": "interview", "next": {"date": "2026-12-22"}},
                {"company": "Globex Data", "status": "no-response", "next": None},
            ]}, f)
        for rel, body in [
            ("Prep/Stories.html", "<title>Systems, Networking: very long subtitle explaining the architecture guide</title>"),
            ("Acme/Acme - Interview Prep.html", "<title>Acme — Technical Prep</title>"),
            ("Globex/globex_company_profile.html", "<title>Globex Data — Company Profile</title>"),
            ("Globex/Globex_Interview_Plan.md", "plain text no heading"),
        ]:
            path = os.path.join(jobs_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
        by_rel = {i["rel"]: i for i in bi.gather_prep(Path(jobs_dir))}
        self.assertEqual(by_rel["Prep/Stories.html"]["section"], "shared")
        self.assertEqual(by_rel["Prep/Stories.html"]["short_label"], "Systems, Networking")
        self.assertEqual(by_rel["Acme/Acme - Interview Prep.html"]["section"], "active")
        self.assertEqual(by_rel["Acme/Acme - Interview Prep.html"]["next_date"], "2026-12-22")
        self.assertEqual(by_rel["Acme/Acme - Interview Prep.html"]["short_label"], "Technical Prep")
        self.assertEqual(by_rel["Globex/globex_company_profile.html"]["section"], "archived")
        self.assertEqual(by_rel["Globex/globex_company_profile.html"]["short_label"], "Company Profile")
        self.assertEqual(by_rel["Globex/Globex_Interview_Plan.md"]["short_label"], "Interview Plan")

    def test_build_index_one_prep_picker_and_readable_text(self):
        import re
        css = h.load("build_index").HTML_TEMPLATE.split("<style>")[1].split("</style>")[0]
        # select.ctl sets display too, so a bare .prep-sel rule loses to it and both pickers show.
        self.assertIn("select.prep-sel{display:none", css)
        self.assertIn("select.prep-sel{display:block}", css)
        self.assertNotRegex(css, r"(?m)^\s*\.prep-sel\{")
        sizes = [float(x) for x in re.findall(r"font-size:([\d.]+)px", css)]
        self.assertGreater(len(sizes), 5)
        self.assertGreaterEqual(min(sizes), 12)

    def test_build_index_markdown_rendering(self):
        import shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        tpl = h.load("build_index").HTML_TEMPLATE
        js = tpl[tpl.index("function esc(s) {"):tpl.index("// State\n")]
        cases = {
            "rule": "a\n\n---\n\nb",
            "rtl": "Apply: \u05e9\u05dc\u05d5\u05dd \u05e2\u05d5\u05dc\u05dd \u05d8\u05d5\u05d1",
            "ltr": "Plain English with one \u05de\u05d9\u05dc\u05d4 inside a long line of words",
            "bold": "\u05ea\u05d5\u05e6\u05d0\u05d5\u05ea: **2 Apply**",
            "cell": "| Role | Link |\n|---|---|\n| Dev | https://www.example.com/jobs/1?a=1&b=2 |",
            "prose": "See https://example.com/a. Then [docs](https://example.com/b).",
            "parens": "(see https://example.com/Foo_(bar)) and https://example.com/z).",
            "boldlink": "[**t**](https://example.com/b) **https://example.com/q**",
            "nul": "`\0" + "0\0` a \0" + "0\0 b",
            "codeurl": "[a](https://example.com/`x`)",
            "code": "Run `https://example.com/c` and `**x**`",
            "unsafe": "<img src=x onerror=1> [x](javascript:1) https://example.com/\"onx=1",
        }
        out = subprocess.run([node, "-e", js + "\nconst c=" + json.dumps(cases) +
                              ";console.log(JSON.stringify(Object.fromEntries(Object.entries(c).map(([k,v])=>[k,renderMd(v)]))))"],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        r = json.loads(out.stdout)
        self.assertIn("<hr>", r["rule"])
        self.assertNotIn("---", r["rule"])
        self.assertTrue(r["rtl"].startswith('<p dir="rtl" lang="he">'), r["rtl"])
        self.assertTrue(r["ltr"].startswith('<p dir="ltr" lang="en">'), r["ltr"])
        self.assertIn('<strong dir="ltr" lang="en">2 Apply</strong>', r["bold"])
        self.assertIn('href="https://www.example.com/jobs/1?a=1&amp;b=2"', r["cell"])
        self.assertIn(">example.com</bdi></a>", r["cell"])
        self.assertIn('href="https://example.com/a"', r["prose"])
        self.assertIn("</a>. Then ", r["prose"])
        self.assertEqual(r["prose"].count("<a "), 2)
        self.assertIn('href="https://example.com/Foo_(bar)"', r["parens"])
        self.assertIn('href="https://example.com/z"', r["parens"])
        self.assertIn('<strong dir="ltr" lang="en">t</strong></a>', r["boldlink"])
        self.assertIn('href="https://example.com/q"', r["boldlink"])
        self.assertNotIn("**", r["boldlink"])
        self.assertNotIn("undefined", r["nul"])
        self.assertNotRegex(r["codeurl"], r'href="[^"]*<')
        self.assertNotIn("<a ", r["code"])
        self.assertIn("**x**", r["code"])
        self.assertNotIn("<img", r["unsafe"])
        self.assertNotIn("javascript:1\"", r["unsafe"])
        self.assertIn('href="https://example.com/"', r["unsafe"])

    def test_weighted_score_and_check_days(self):
        brp = h.load("build_results_page")
        s_high = brp.weighted_score({"required": 4, "matched": 4, "level": "ok", "commute": "near", "location_check": "ok"}, {}, "High")
        s_pend = brp.weighted_score({"required": 4, "matched": 4, "level": "ok", "commute": "train", "location_check": "train city, work mode unknown"}, {"check_days": True}, "High")
        s_low = brp.weighted_score({"required": 4, "matched": 4, "level": "ok", "commute": "near", "location_check": "ok"}, {}, "Low")
        self.assertEqual(s_high, 10.0)
        self.assertGreater(s_pend, 8.0)
        self.assertLessEqual(s_low, 4.9)

    def test_build_index_ui_and_escaping_guards(self):
        bi = h.load("build_index")
        tpl = bi.HTML_TEMPLATE
        self.assertIn('label: "Jobs"', tpl)
        self.assertIn("--mut:#9aa4b8", tpl)
        self.assertIn('id="prepSel"', tpl)
        self.assertIn('id="archToggle"', tpl)
        self.assertIn("const encodePath =", tpl)
        self.assertNotIn("encodeURI(", tpl)
        self.assertIn("No triage runs found yet.", tpl)
        self.assertIn("--medium:#7f5200", tpl)
        self.assertIn("liOpen", tpl)
        self.assertNotIn('themeBtn.setAttribute("aria-pressed"', tpl)
        # _match_company_meta edge cases
        self.assertEqual(bi._match_company_meta("", [{"company": "Acme", "status": "applied"}])["section"], "active")
        self.assertEqual(bi._match_company_meta("Acme", [])["status"], "")
        self.assertEqual(bi._match_company_meta("AI", [{"company": "AI Corp", "status": "interview"}])["status"], "")
        self.assertEqual(bi._match_company_meta("AI", [{"company": "AI", "status": "interview"}])["status"], "interview")
        self.assertEqual(bi._match_company_meta("Acme", [
            {"company": "Acme", "status": "rejected"},
            {"company": "Acme", "status": "interview", "next": {"date": "2026-12-22"}},
        ])["status"], "interview")
        # _short_prep_label Hebrew prefix stripping and empty fallback
        self.assertEqual(bi._short_prep_label("Acme", "הכנה ל־Acme ראיון טכני", "x"), "ראיון טכני")
        self.assertEqual(bi._short_prep_label("Acme", "הכנה ל-Acme", "x"), "Acme")
        self.assertEqual(bi._short_prep_label("Acme", "Acme — ", "x"), "Acme")
        # </script> escaping in report_md payload + reposts_merged summation
        jobs_dir = os.path.join(self.tmp, "jobs_escape")
        for run, rm in [("RunA - 2026-01-01", 2), ("RunB - 2026-01-02", 3)]:
            rdir = os.path.join(jobs_dir, "Triage", run)
            os.makedirs(rdir, exist_ok=True)
            with open(os.path.join(rdir, "prefilter.json"), "w", encoding="utf-8") as f:
                json.dump({"read": 1, "reposts_merged": rm, "rows": []}, f)
            with open(os.path.join(rdir, "jobs.html"), "w", encoding="utf-8") as f:
                f.write("<html></html>")
        with open(os.path.join(jobs_dir, "Triage", "Triage - RunB - 2026-01-02.md"), "w", encoding="utf-8") as f:
            f.write("# Report\n\n</script><script>alert(1)</script>\n")
        code, _, err = h.run_main(bi, ["--jobs-folder", jobs_dir])
        self.assertEqual(code, 0, err)
        idx_html = h.read(os.path.join(jobs_dir, "index.html"))
        self.assertNotIn("</script><script>alert(1)", idx_html)
        self.assertIn("<\\/script>", idx_html)
        comb_pf = json.loads(h.read(os.path.join(jobs_dir, "Triage", "_all", "prefilter.json")))
        self.assertEqual(comb_pf["reposts_merged"], 5)

    def test_build_results_page_ui_and_security_guards(self):
        brp = h.load("build_results_page")
        page = brp.PAGE
        self.assertIn('let af="Active",aq="",ak="last",ad=-1;', page)
        self.assertIn('as.id="apsort"', page)
        self.assertIn('"Jobs ("+DATA.rows.length+")"', page)
        self.assertNotIn("Newest posted", page)
        self.assertIn("--low:#57606a", page)
        self.assertIn("--medium:#7f5200", page)
        self.assertIn("--high:#156e2f", page)
        self.assertIn("--other:#0860ca", page)
        self.assertIn("--due:#ff7b72", page)
        self.assertIn("--low:#9198a1", page)
        self.assertIn("isIsoDate", page)
        self.assertIn(r"/^\d{4}-\d{2}-\d{2}$/", page)
        self.assertIn(" (overdue)", page)
        self.assertIn(" (today)", page)
        self.assertIn("dismissed hidden", page)
        self.assertIn('tabs.addEventListener("keydown"', page)
        self.assertIn('b.id="tab-"+k', page)
        self.assertIn("dt.getMonth()===m-1", page)
        self.assertIn("<main>", page)
        self.assertNotIn('aria-pressed', page.split("const apply=")[1].split("btn.onclick=")[0])
        # __TITLE__ escapes &, <, and quotes
        app_path = os.path.join(self.tmp, "apps_title.json")
        out_path = os.path.join(self.tmp, "apps_title.html")
        with open(app_path, "w", encoding="utf-8") as f:
            json.dump({"applications": []}, f)
        code, _, err = h.run_main(brp, ["--applications", app_path, "--out", out_path, "--title", 'R&D "A" <B>'])
        self.assertEqual(code, 0, err)
        rendered = h.read(out_path)
        self.assertIn("<title>R&amp;D &quot;A&quot; &lt;B&gt;</title>", rendered)
        self.assertIn("<h1>R&amp;D &quot;A&quot; &lt;B&gt;</h1>", rendered)

    def test_office_distance_policies_and_cache(self):
        od = h.load("office_distance")
        jobs_dir = os.path.join(self.tmp, "jobs_od")
        run_dir = os.path.join(jobs_dir, "Triage", "Run - 2026-01-01")
        os.makedirs(run_dir, exist_ok=True)
        with open(os.path.join(jobs_dir, "company_policies.json"), "w", encoding="utf-8") as f:
            json.dump({"Acme": {"cities": {"Tel Aviv": {"address": "Leonardo Da Vinci 2, Tel Aviv"}}}}, f)
        pf = os.path.join(run_dir, "prefilter.json")
        vp = os.path.join(run_dir, "verdicts.json")
        with open(pf, "w", encoding="utf-8") as f:
            json.dump({"rows": [
                {"id": "1", "company": "Acme", "location": "Tel Aviv, Israel", "commute": "train"},
                {"id": "2", "company": "Acme", "location": "Tel Aviv, Israel", "commute": "train"},
            ]}, f)
        with open(vp, "w", encoding="utf-8") as f:
            json.dump({"1": {"verdict": "High", "check_days": True}, "2": {"verdict": "Medium"}}, f)
        calls = []
        orig_locate = od.locate
        od.locate = lambda a, comp, city, addr=None: (calls.append((comp, city, addr)), {"station": "Tel Aviv-HaShalom", "walk_m": 500, "walk_min": 7, "status": "ok"})[1]
        try:
            code, _, err = h.run_main(od, ["--prefilter", pf, "--verdicts", vp])
            self.assertEqual(code, 0, err)
            self.assertEqual(len(calls), 1, "same company/city/address should be cached per run")
            self.assertEqual(calls[0][2], "Leonardo Da Vinci 2, Tel Aviv")
        finally:
            od.locate = orig_locate

    def test_render_and_check_pdf_mock(self):
        rc = h.load("render_and_check")
        pdf = os.path.join(self.tmp, "dummy.pdf")
        with open(pdf, "wb") as f:
            f.write(b"%PDF-1.4\n/Type /Page\n/Type /Page\n")
        orig_run = rc.run_tool
        rc.run_tool = lambda cmd: (0, "Pages: 2\nPage size: 612 x 792 pts", "") if cmd[0] == "pdfinfo" else (0, "Engineer with [N] years", "") if cmd[0] == "pdftotext" else (None, "", "")
        try:
            issues, info = rc.check_pdf(pdf, page_limit=1, banned_phrases=rc.DEFAULT_BANNED)
            self.assertEqual(info["pages"], 2)
            self.assertTrue(any("exceeds limit 1" in i for i in issues))
            self.assertTrue(any("[N]" in i for i in issues))
        finally:
            rc.run_tool = orig_run

    def test_fetch_careers_catalog_lookup(self):
        fc = h.load("fetch_careers")
        cfg = os.path.join(self.tmp, "cfg.txt")
        with open(cfg, "w", encoding="utf-8") as f:
            f.write("companies:\n  - name: Cato Networks\n")
        comps = fc.load_companies(cfg)
        self.assertEqual(comps[0]["ats"], "greenhouse")
        self.assertEqual(comps[0]["id"], "catonetworks")
        self.assertTrue(any(c["name"] == "cato networks" for c in fc.catalog_companies()))

    def test_track_add_auto_links_triage(self):
        tk = h.load("track")
        jobs_dir = os.path.join(self.tmp, "jobs_tk")
        tdir = os.path.join(jobs_dir, "Triage", "Run - 2026-01-01")
        os.makedirs(tdir, exist_ok=True)
        with open(os.path.join(tdir, "prefilter.json"), "w", encoding="utf-8") as f:
            json.dump({"rows": [{"id": "gh-99", "company": "Acme", "title": "Senior C++ Engineer", "link": "https://example.com/99"}]}, f)
        with open(os.path.join(tdir, "verdicts.json"), "w", encoding="utf-8") as f:
            json.dump({"gh-99": {"verdict": "High", "reason": "strong fit"}}, f)
        code, _, err = h.run_main(tk, ["--jobs-folder", jobs_dir, "add", "--company", "Acme", "--role", "Senior C++ Engineer"])
        self.assertEqual(code, 0, err)
        with open(os.path.join(jobs_dir, "Applications", "applications.json"), encoding="utf-8") as f:
            app = json.load(f)["applications"][0]
        self.assertEqual(app["job_id"], "gh-99")
        self.assertEqual(app["triage"]["verdict"], "High")


class ImportWhatsAppTest(Tmp):
    SAMPLE = (
        "01/11/2026, 09:00 - Old Sender: דרוש מהנדס C++ בכיר לחברת אקמי בתל אביב, 5 שנות ניסיון ב-Linux ו-networking, היברידי יומיים מהבית.\n"
        "28/11/2026, 10:15 - System joined using this group's invite link\n"
        "28/11/2026, 10:16 - Alice: בוקר טוב, מישהו מכיר?\n"
        "29/11/2026, 11:30 - Dana: 🔥 משרה: Senior Embedded C++ Engineer\n"
        "חברה: ExampleNet\n"
        "מיקום: חיפה, היברידי (יומיים מהבית)\n"
        "דרישות: 5+ שנות ניסיון ב-C/C++ ולינוקס, רשתות ותקשורת.\n"
        "https://www.linkedin.com/jobs/view/9876543210/?trackingId=abc123\n"
        "[30/11/2026, 14:22:05] Bob: Hiring: Staff Networking Software Engineer at DemoCorp in Tel Aviv (hybrid, 2 days).\n"
        "Requirements: 7+ years C++, Linux, SONiC/SAI. Apply: https://boards.greenhouse.io/democorp/jobs/42\n"
        "[12/1/26, 8:28:43 AM] - You joined via invite link\n"
        "[12/1/26, 10:05:00 AM] - Carol: Open position: Senior Firmware Engineer at SampleChip in Rehovot (hybrid, 2 days).\n"
        "Requirements: 5+ years embedded C, Linux, networking. https://jobs.lever.co/samplechip/123\n"
    )

    def test_import_zip_filters_and_deduplicates(self):
        import zipfile
        mod = h.load("import_whatsapp")
        zpath = os.path.join(self.tmp, "WhatsApp Chat.zip")
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("chat.txt", self.SAMPLE)
        out_dir = os.path.join(self.tmp, "postings")
        code, stdout, err = h.run_main(mod, [
            "--export", zpath, "--out", out_dir, "--group", "tech-jobs", "--since", "2026-11-20"
        ])
        self.assertEqual(code, 0, err)
        self.assertIn("saved=3", stdout)
        rows = postings_io.load(out_dir)
        self.assertEqual(len(rows), 3)
        by_loc = {r["location"]: r for r in rows}
        self.assertIn("Haifa", by_loc)
        self.assertEqual(by_loc["Haifa"]["company"], "ExampleNet")
        self.assertEqual(by_loc["Haifa"]["link"], "https://www.linkedin.com/jobs/view/9876543210/")
        self.assertEqual(by_loc["Haifa"]["source"], "whatsapp:tech-jobs")
        self.assertIn("Tel Aviv", by_loc)
        self.assertEqual(by_loc["Tel Aviv"]["company"], "DemoCorp")
        self.assertIn("Rehovot", by_loc)
        self.assertEqual(by_loc["Rehovot"]["posted"], "2026-12-01")
        # Rerun skips duplicates
        code2, stdout2, err2 = h.run_main(mod, [
            "--export", zpath, "--out", out_dir, "--group", "tech-jobs", "--since", "2026-11-20"
        ])
        self.assertEqual(code2, 0, err2)
        self.assertIn("saved=0 skipped_dup=3", stdout2)


class FetchTelegramTest(Tmp):
    PAGE1 = (
        '<div class="tgme_widget_message_wrap"><div data-post="demo_jobs/102">'
        '<div class="tgme_widget_message_text">Hiring: Senior C++ Embedded Engineer at DemoNet<br/>'
        'Location: Haifa (hybrid, 2 days). 5+ years C/C++ Linux.<br/>'
        '<a href="https://boards.greenhouse.io/demonet/jobs/77">Apply</a></div>'
        '<time datetime="2026-11-30T10:00:00+00:00"></time></div></div>'
        '<div class="tgme_widget_message_wrap"><div data-post="demo_jobs/101">'
        '<div class="tgme_widget_message_text">Good morning everyone!</div>'
        '<time datetime="2026-11-29T08:00:00+00:00"></time></div></div>'
    )
    PAGE2 = (
        '<div class="tgme_widget_message_wrap"><div data-post="demo_jobs/100">'
        '<div class="tgme_widget_message_text">Old post: Senior Engineer in Tel Aviv, 5+ years C++ Linux networking.</div>'
        '<time datetime="2026-10-01T08:00:00+00:00"></time></div></div>'
    )

    def test_fetch_channel_paginates_filters_and_deduplicates(self):
        mod = h.load("fetch_telegram")
        pages = {
            "https://t.me/s/demo_jobs": self.PAGE1,
            "https://t.me/s/demo_jobs?before=101": self.PAGE2,
        }
        out_dir = os.path.join(self.tmp, "postings")
        st = mod.fetch_channel(
            "demo_jobs", out_dir, since="2026-11-20", delay=0, fetcher=lambda u: pages.get(u, "")
        )
        self.assertEqual(st["pages"], 2)
        self.assertEqual(st["saved"], 1)
        rows = postings_io.load(out_dir)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], "tg-demo_jobs-102")
        self.assertEqual(rows[0]["location"], "Haifa")
        self.assertEqual(rows[0]["link"], "https://boards.greenhouse.io/demonet/jobs/77")
        self.assertEqual(rows[0]["source"], "telegram:demo_jobs")
        # Rerun skips duplicate
        st2 = mod.fetch_channel(
            "demo_jobs", out_dir, since="2026-11-20", delay=0, fetcher=lambda u: pages.get(u, "")
        )
        self.assertEqual(st2["saved"], 0)
        self.assertEqual(st2["skipped_dup"], 1)

    def test_fetch_channel_splits_digest_posts(self):
        mod = h.load("fetch_telegram")
        digest_html = (
            '<div class="tgme_widget_message_wrap"><div data-post="digest_ch/500">'
            '<div class="tgme_widget_message_text">'
            '<b>📬</b> <b>Software Engineering</b> — 2 new roles<br/><br/>'
            '<b>🔹</b> <a href="https://example.com/j1">Senior C++ Engineer</a><br/>'
            '<b>🏢</b> AlphaNet · <b>📍</b> Tel Aviv · <b>🧑</b> 5+ years<br/><br/>'
            '<b>🔹</b> <a href="https://example.com/j2">Embedded Systems Engineer</a><br/>'
            '<b>🏢</b> BetaChip · <b>📍</b> Haifa (Remote) · <b>🧑</b> 7+ years'
            '</div><time datetime="2026-11-30T10:00:00+00:00"></time></div></div>'
        )
        out_dir = os.path.join(self.tmp, "digest_postings")
        st = mod.fetch_channel(
            "digest_ch", out_dir, since="2026-11-20", delay=0, fetcher=lambda u: digest_html if "before=" not in u else ""
        )
        self.assertEqual(st["saved"], 2)
        rows = postings_io.load(out_dir)
        self.assertEqual([r["id"] for r in rows], ["tg-digest_ch-500-1", "tg-digest_ch-500-2"])
        self.assertEqual(rows[0]["company"], "AlphaNet")
        self.assertEqual(rows[0]["location"], "Tel Aviv")
        self.assertEqual(rows[1]["company"], "BetaChip")
        self.assertEqual(rows[1]["mode"], "Remote")
        # With title_matchers derived from target_titles, non-matching roles are filtered out automatically
        fc = h.load("fetch_careers")
        pats = fc.derive_title_matchers(["Senior C++ Engineer"], ["embedded"])
        out_dir2 = os.path.join(self.tmp, "digest_filtered")
        digest_noisy = digest_html.replace("Embedded Systems Engineer", "Account Executive Sales")
        st2 = mod.fetch_channel(
            "digest_ch", out_dir2, since="2026-11-20", delay=0, title_matchers=pats,
            fetcher=lambda u: digest_noisy if "before=" not in u else "",
        )
        self.assertEqual(st2["saved"], 1)
        self.assertEqual(postings_io.load(out_dir2)[0]["title"], "Senior C++ Engineer")

    def test_clean_url_and_jd_enrichment(self):
        wa = h.load("import_whatsapp")
        tg = h.load("fetch_telegram")
        self.assertEqual(
            wa.clean_url("https://example.com/careers/?utm_source=telegram&amp;utm_medium=ch&id=5"),
            "https://example.com/careers/?id=5",
        )
        self.assertFalse(tg.is_direct_job_url("https://example.com/careers/"))
        self.assertTrue(tg.is_direct_job_url("https://example.com/careers/co/israel/123/senior-cpp"))
        rec = {
            "id": "tg-x-1", "title": "Senior C++ Engineer", "company": "Acme",
            "location": "", "mode": "unknown", "link": "https://example.com/jobs/123",
            "body": "Senior C++ Engineer at Acme",
        }
        jd_html = '<script type="application/ld+json">{"@type":"JobPosting","description":"<p>We are looking for a Senior C++ Engineer in Tel Aviv (Hybrid, 2 days) with 5+ years of Linux networking, embedded systems, and Python automation experience.</p>"}</script>'
        enriched = tg.enrich_from_link(rec, page_fetcher=lambda u: jd_html)
        self.assertIn("Linux networking", enriched["body"])
        self.assertEqual(enriched["location"], "Tel Aviv")
        self.assertEqual(enriched["mode"], "Hybrid (2 days)")


class FetchCareersPhenomTest(Tmp):
    def test_phenom_parses_search_and_jsonld(self):
        fc = h.load("fetch_careers")
        orig_post, orig_get = fc.post_json, fc.get
        try:
            fc.post_json = lambda url, body, timeout=30: json.dumps({
                "refineSearch": {
                    "totalHits": 1,
                    "data": {"jobs": [{
                        "jobId": "2027014", "jobSeqNo": "EX2027014",
                        "title": "Senior Modeling Software Engineer",
                        "cityStateCountry": "Tel Aviv-Yafo, Israel",
                        "postedDate": "2026-10-12T00:00:00.000+0000",
                        "descriptionTeaser": "Short teaser",
                    }]}
                }
            })
            fc.get = lambda url, timeout=30, accept="application/json": (
                '<script type="application/ld+json">{"description":"<p>Build ASIC functional simulator in C++.</p>"}</script>'
            )
            jobs = fc.phenom({"name": "Demo", "id": "careers.example.com"}, lambda j: True, set())
            self.assertEqual(len(jobs), 1)
            self.assertEqual(jobs[0]["id"], "2027014")
            self.assertIn("ASIC functional simulator", jobs[0]["description"])
            self.assertIn("/EX2027014/", jobs[0]["link"])
        finally:
            fc.post_json, fc.get = orig_post, orig_get

    def test_ssot_derivation_and_short_companies(self):
        fc = h.load("fetch_careers")
        cp = h.load("crawl_postings")
        pats = fc.derive_title_matchers(
            ["Staff Software Engineer", "Senior C++ Engineer", "AI Infrastructure Engineer"],
            ["kernel", "asic"],
        )
        match = lambda t: any(p.search(t) for p in pats)
        self.assertTrue(match("Senior Software Engineer"))
        self.assertTrue(match("C++ Systems Developer"))
        self.assertTrue(match("AI Infrastructure Architect"))
        self.assertTrue(match("Linux Kernel Engineer"))
        self.assertFalse(match("Retail Store Manager"))
        self.assertFalse(match("Software QA Analyst"))

        cfg = os.path.join(self.tmp, "ssot.md")
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(
                "city: Haifa\nnearby_cities: [Nesher]\ntrain_cities: [Tel Aviv, Lod, Ramla]\n"
                "market: israel\ntarget_titles: [Staff Software Engineer, Senior C++ Engineer, AI Infrastructure Engineer]\n"
                "companies:\n  - Cisco\n  - Cato Networks\n"
            )
        comps = fc.load_companies(cfg)
        self.assertEqual([c["ats"] for c in comps], ["phenom", "greenhouse"])
        searches = cp.target_searches(cfg)
        self.assertTrue(2 <= len(searches) <= 6, searches)
        self.assertTrue(any("OR" in s["keywords"] for s in searches))

    def test_comeet_init_detect_and_enrich(self):
        import io
        from contextlib import redirect_stdout
        fc = h.load("fetch_careers")
        ft = h.load("fetch_telegram")
        page = '<script>COMEET.init({"company-uid":"AA.001","token":"0123456789ABCDEF0123456789ABCDEF"});</script>'
        orig_get = fc.get
        try:
            fc.get = lambda url, timeout=30, accept="text/html": page
            buf = io.StringIO()
            with redirect_stdout(buf):
                fc.detect("https://example.com/positions/position-1a_2b3")
            out = buf.getvalue()
            self.assertIn("ats: comeet", out)
            self.assertIn("id: AA.001", out)
            self.assertIn("token: 0123456789ABCDEF0123456789ABCDEF", out)
        finally:
            fc.get = orig_get

        api_resp = json.dumps({
            "workplace_type": "Hybrid",
            "location": {"city": "Tel Aviv-Yafo", "street_name": "10 Main St"},
            "details": [{"name": "Requirements", "value": "<p>5+ years C++ and Linux systems engineering with networking protocols.</p>"}],
        })
        fake_pages = {
            "https://example.com/positions/position-1a_2b3": page,
            "https://www.comeet.co/careers-api/2.0/company/AA.001/positions/1A.2B3?token=0123456789ABCDEF0123456789ABCDEF&details=true": api_resp,
        }
        rec = {"title": "Senior C++", "company": "Example", "link": "https://example.com/positions/position-1a_2b3",
               "body": "short teaser", "location": "", "mode": "unknown"}
        ft.enrich_from_link(rec, page_fetcher=lambda u: fake_pages[u])
        self.assertIn("Linux systems engineering", rec["body"])
        self.assertEqual(rec["location"], "Tel Aviv-Yafo")
        self.assertEqual(rec["mode"], "Hybrid")

    def test_linkedin_connections_index_and_outreach_status(self):
        import zipfile
        il = h.load("import_linkedin")
        tr = h.load("track")
        li_zip = os.path.join(self.tmp, "li.zip")
        with zipfile.ZipFile(li_zip, "w") as z:
            z.writestr(
                "Connections.csv",
                "Notes:\n\"Export note\"\n\n"
                "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
                "Dana,Example,https://www.linkedin.com/in/dana-example,,Example Systems,Talent Acquisition Partner,01 Nov 2026\n"
                "Ben,Example,https://www.linkedin.com/in/ben-example,,Example Systems,Software Engineer,02 Nov 2026\n",
            )
        conns = il.read_connections(li_zip)
        idx = il.build_connections_index(conns)
        self.assertEqual(idx["total"], 2)
        ents = idx["by_company"]["examplesystems"]
        self.assertEqual(ents[0]["name"], "Dana Example")  # recruiter sorted before IC

        self.assertIn("outreach", tr.STATUSES)
        self.assertEqual(tr.NEXT["outreach"][0], 3)
        p = subprocess.run(
            [sys.executable, os.path.join(h.SCRIPTS, "track.py"), "--jobs-folder", self.tmp, "add",
             "--company", "Example Systems", "--role", "Senior SWE",
             "--status", "outreach", "--date", "2026-12-01",
             "--channel", "LinkedIn", "--contact", "Dana Example"],
            capture_output=True, text=True,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("(outreach)", p.stdout)
        self.assertIn("2026-12-04", p.stdout)


class PostingFieldsTest(unittest.TestCase):
    """Requirements, nice-to-have and stack come from the pre-filter, so the page does not parse posting text."""
    BODY = """About us
We build fast storage.
Requirements:
- 5+ years of C++ experience
- Strong Linux and multithreading skills
Nice to have:
- Rust or Golang
- RDMA / DPDK
We offer: free lunch"""

    def test_extraction(self):
        tp = h.load("triage_prefilter")
        self.assertEqual(tp.requirements(self.BODY), ["5+ years of C++ experience", "Strong Linux and multithreading skills"])
        self.assertEqual(tp.nice_to_have(self.BODY), ["Rust or Golang", "RDMA / DPDK"])
        stack = tp.stack(self.BODY)
        for t in ("C++", "Linux", "Multithreading", "Rust", "Golang", "RDMA", "DPDK"):
            self.assertIn(t, stack)
        self.assertNotIn("C", stack, "a bare C must not match inside other words")
        self.assertEqual(tp.stack("Go to the office, we go fast"), [], "the verb Go must not count as the language")

    def test_page_carries_fields(self):
        tmp = tempfile.mkdtemp(prefix="jobkit-test-")
        try:
            out = os.path.join(tmp, "out")
            pf = {"read": 1, "rows": [{"id": "1", "title": "Engineer", "company": "Acme", "location": "Tel Aviv",
                                       "mode": "Hybrid", "link": "https://example.com/1", "years": "5+", "level": "ok",
                                       "matched": 1, "required": 2, "commute": "near", "status": "review",
                                       "reasons": [], "hints": [], "requirements": ["5+ years of C++"],
                                       "nice_to_have": ["Rust"], "stack": ["C++", "Linux"]}]}
            os.makedirs(out)
            with open(os.path.join(out, "prefilter.json"), "w", encoding="utf-8") as f:
                json.dump(pf, f)
            postings_io.add(os.path.join(out, "postings"), {"id": "1", "title": "Engineer", "company": "Acme",
                                                              "location": "Tel Aviv", "body": self.BODY})
            page = os.path.join(tmp, "jobs.html")
            code, _, err = h.run_main(h.load("build_results_page"), ["--prefilter", os.path.join(out, "prefilter.json"), "--out", page])
            self.assertEqual(code, 0, err)
            html = h.read(page)
            self.assertIn('#sl tr.row td[data-label="Match"]', html, "phone card rules must be scoped to the shortlist, not the Applications table")
            self.assertIn("#ap tr.row", html)
            self.assertIn("shortlist-pins", html, "pins are kept in the browser, not in any file")
            self.assertNotIn('button[data-f="Pinned"]', html, "Pinned floats rows to top instead of being a filter button")
            self.assertIn('const pa=pins.has(a.id)?1:0,pb=pins.has(b.id)?1:0;if(pa!==pb)return pb-pa;', html, "pinned rows sort to top")
            self.assertIn('["High","Medium","Low","To rank","All"]', html, "primary match filters use High/Medium/Low/All")
            _, data = h.page_data(html)
            row = data["rows"][0]
            self.assertEqual(row["stack"], ["C++", "Linux"])
            self.assertEqual(row["requirements"], ["5+ years of C++"])
            self.assertEqual(row["nice_to_have"], ["Rust"])
            self.assertEqual(data["brief"], "1 posting", "summary does not repeat the filter chip counts")
        finally:
            shutil.rmtree(tmp, True)


class HubAlwaysBuiltTest(unittest.TestCase):
    def test_recheck_410_and_partial_listings_and_shortlist_fallback(self):
        rc = h.load("recheck_open")
        fc = rc.fetch_careers
        brp = h.load("build_results_page")

        # 1. LinkedIn HTTP 410 marks posting closed without crashing
        def li_srv(method, path, q, body):
            if path.endswith("/jobPosting/901"):
                return 410, "text/html", "Gone"
            if path.endswith("/jobPosting/902"):
                return 200, "text/html", '<h2 class="top-card-layout__title">Eng</h2><button data-tracking-control-name="public_jobs_apply-link-onsite">Apply</button>'
            return 404, "text/html", ""
        with h.MockServer(li_srv) as s:
            res = rc.check_linkedin([{"id": "901"}, {"id": "902"}], delay=0, base=s.url)
        self.assertEqual(res, {"901": True, "902": False})

        # 2. Partial SmartRecruiters and Oracle listings raise under strict=True -> not checked (not falsely closed)
        orig_get = fc.get
        try:
            def mock_partial(url):
                first = "offset=0" in url
                if "smartrecruiters" in url:
                    return json.dumps({"totalFound": 10, "content": [{"id": "1", "name": "A"}] if first else []})
                return json.dumps({"items": [{"TotalJobsCount": 10, "requisitionList": [{"Id": "1", "Title": "A"}] if first else []}]})
            fc.get = mock_partial
            self.assertEqual(rc.check_company("smartrecruiters", {"name": "SR", "id": "sr"}, [{"id": "sr-999"}]), {})
            self.assertEqual(rc.check_company("oracle", {"name": "OR", "id": "or", "token": "CX"}, [{"id": "or-999"}]), {})
        finally:
            fc.get = orig_get

        # 3. shortlist.html -> jobs.html fallback and missing triage folder -> empty href
        tmp = tempfile.mkdtemp(prefix="jobkit-fb-")
        try:
            run_ok = os.path.join(tmp, "Triage", "Run1")
            os.makedirs(run_ok)
            open(os.path.join(run_ok, "jobs.html"), "w").write("<html></html>")
            os.makedirs(os.path.join(tmp, "Applications"))
            apps_p = os.path.join(tmp, "Applications", "applications.json")
            with open(apps_p, "w", encoding="utf-8") as f:
                json.dump({"applications": [
                    {"id": "a1", "company": "Acme", "role": "Dev", "status": "applied", "triage": {"folder": "Triage/Run1", "page": "Triage/Run1/shortlist.html"}},
                    {"id": "a2", "company": "Old", "role": "Dev", "status": "rejected", "triage": {"folder": "Triage/Deleted", "page": "Triage/Deleted/shortlist.html"}},
                ]}, f)
            loaded = brp.load_apps(apps_p, tmp, os.path.join(tmp, "Applications", "applications.html"))
            self.assertTrue(loaded[0]["triage"]["href"].endswith("Run1/jobs.html"))
            self.assertEqual(loaded[1]["triage"]["href"], "")
        finally:
            shutil.rmtree(tmp, True)

    def test_hub_is_created_when_missing(self):
        tmp = tempfile.mkdtemp()
        try:
            sys.path.insert(0, h.SCRIPTS) if h.SCRIPTS not in sys.path else None
            from _common import maybe_rebuild_index, skill_version
            self.assertFalse(os.path.exists(os.path.join(tmp, "index.html")))
            maybe_rebuild_index(tmp)
            hub = os.path.join(tmp, "index.html")
            self.assertTrue(os.path.exists(hub), "the hub is always built")
            html = h.read(hub)
            self.assertIn('id="hubTitle"', html)
            ver = skill_version()
            if ver:
                self.assertRegex(ver, r"^\d{2}-\d{2}-\d{2}-[0-9a-f]{4}$")
                self.assertIn(f'"version": "{ver}"', html)
        finally:
            shutil.rmtree(tmp, True)


class UpdateSkillTest(Tmp):
    def _make_tarball(self, files):
        import io, tarfile
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for name, content in files.items():
                data = content.encode("utf-8")
                ti = tarfile.TarInfo(name=name)
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))
        return buf.getvalue()

    def test_version_file_and_standalone_update(self):
        sys.path.insert(0, h.SCRIPTS) if h.SCRIPTS not in sys.path else None
        from _common import skill_version
        us = h.load("update_skill")

        skill_dir = os.path.join(self.tmp, "job-kit")
        os.makedirs(os.path.join(skill_dir, "private"), exist_ok=True)
        with open(os.path.join(skill_dir, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("# old\n")
        with open(os.path.join(skill_dir, "VERSION"), "w", encoding="utf-8") as f:
            f.write("26-12-01-aaaa\n")
        with open(os.path.join(skill_dir, "stale.txt"), "w", encoding="utf-8") as f:
            f.write("remove me\n")
        with open(os.path.join(skill_dir, "private", "keep.txt"), "w", encoding="utf-8") as f:
            f.write("secret\n")

        self.assertEqual(skill_version(skill_dir), "26-12-01-aaaa")
        self.assertEqual(us.format_version("2026-12-14T10:00:00Z", "67a7e530000"), "26-12-14-67a7")

        tar_bytes = self._make_tarball({
            "Skills-and-Tools-main/job-kit/SKILL.md": "# new\n",
            "Skills-and-Tools-main/job-kit/scripts/helper.py": "# ok\n",
            "Skills-and-Tools-main/job-kit/tests/skip.py": "# ignored\n",
            "Skills-and-Tools-main/other-skill/SKILL.md": "# other\n",
            "Skills-and-Tools-main/job-kit/../../escape.txt": "bad\n",
        })
        commits = [
            {"sha": "67a7e5300000", "commit": {"committer": {"date": "2026-12-14T10:00:00Z"}, "message": "new feature\n\nbody"}},
            {"sha": "aaaa11110000", "commit": {"committer": {"date": "2026-12-01T10:00:00Z"}, "message": "old commit"}},
        ]

        def handler(method, path, q, body):
            if path.endswith("/commits"):
                return 200, "application/json", json.dumps(commits)
            if path == "/archive.tar.gz":
                return 200, "application/gzip", tar_bytes
            return 404, "text/plain", "not found"

        with h.MockServer(handler) as s:
            code, out, err = h.run_main(us, ["--check", "--skill-dir", skill_dir, "--api-base", s.url])
            self.assertEqual(code, 0, err)
            self.assertIn("current: 26-12-01-aaaa", out)
            self.assertIn("latest: 26-12-14-67a7", out)
            self.assertIn("1 new commit(s) available", out)

            code, out, err = h.run_main(
                us, ["--apply", "--skill-dir", skill_dir, "--api-base", s.url, "--tarball-url", f"{s.url}/archive.tar.gz"]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("26-12-01-aaaa -> 26-12-14-67a7", out)
            self.assertEqual(h.read(os.path.join(skill_dir, "SKILL.md")), "# new\n")
            self.assertEqual(skill_version(skill_dir), "26-12-14-67a7")
            self.assertTrue(os.path.isfile(os.path.join(skill_dir, "scripts", "helper.py")))
            self.assertFalse(os.path.exists(os.path.join(skill_dir, "stale.txt")))
            self.assertFalse(os.path.exists(os.path.join(skill_dir, "tests")))
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "escape.txt")))
            self.assertEqual(h.read(os.path.join(skill_dir, "private", "keep.txt")), "secret\n")


if __name__ == "__main__":
    unittest.main()
