"""Sanity checks on the skill's data and documents, on the user's config, and on Triage results.

The rail data and config.example.md checks always run. The config and results checks run when a
personal config / Triage results are found (see helpers.py) and print only IDs and counts.
"""
import json, os, re, subprocess, sys, unittest, urllib.parse
from concurrent.futures import ThreadPoolExecutor

import helpers as h

RAIL = os.path.join(h.DATA, "israel-rail.md")
ISRAEL = (29.4, 33.4, 34.2, 35.95)  # lat min, lat max, lon min, lon max
STATUSES = {"review", "low-hint", "unread", "in-progress", "seen-low"}
VERDICTS = {"High", "Medium", "Low"}
ROW_FIELDS = {"id", "title", "company", "location", "mode", "link", "status", "level",
              "required", "matched", "gaps", "reasons", "hints", "file"}
NEWER_FIELDS = {"commute", "location_check", "source"}  # missing only in results made by an older version


def rail_sections():
    text = h.read(RAIL)
    sec = lambda name: (re.search(rf"^## {name}.*?$(.*?)(?=^## |\Z)", text, re.M | re.S) or [None, ""])[1]
    stations = {}
    for line in sec("Stations").splitlines():
        m = re.match(r"^- ([^:]+): (.+)$", line)
        if m:
            stations.setdefault(m.group(1).strip(), []).extend(s.strip() for s in m.group(2).split(";"))
    lines = {}
    for line in sec("Lines").splitlines():
        m = re.match(r"^\s*-\s*([^:]+):\s*(.+)$", line)
        if m:
            lines[m.group(1).strip()] = [c.strip() for c in m.group(2).split(">")]
    return stations, lines


def coords(station):
    m = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+)\s*$", station)
    return (float(m.group(1)), float(m.group(2))) if m else None


def https_url(u):
    p = urllib.parse.urlparse(u or "")
    return p.scheme == "https" and bool(p.netloc) and not re.search(r"[\s\"'<>]", u)


class RailDataTest(unittest.TestCase):
    def setUp(self):
        self.stations, self.lines = rail_sections()

    def test_has_stations_and_lines(self):
        self.assertGreaterEqual(len(self.stations), 20)
        self.assertGreaterEqual(len(self.lines), 3)

    def test_station_names_unique(self):
        names = [s.split("@")[0].strip() for sts in self.stations.values() for s in sts]
        self.assertTrue(all(names), "empty station name")
        dup = sorted({n for n in names if names.count(n) > 1})
        self.assertEqual(dup, [])

    def test_city_listed_once(self):
        text = h.read(RAIL)
        sec = re.search(r"^## Stations.*?$(.*?)(?=^## )", text, re.M | re.S).group(1)
        cities = re.findall(r"^- ([^:]+):", sec, re.M)
        self.assertEqual(sorted({c for c in cities if cities.count(c) > 1}), [])

    def test_line_cities_have_stations(self):
        missing = {f"{name}: {c}" for name, cities in self.lines.items() for c in cities if c not in self.stations}
        self.assertEqual(sorted(missing), [])

    def test_lines_are_well_formed(self):
        for name, cities in self.lines.items():
            with self.subTest(line=name):
                self.assertGreaterEqual(len(cities), 2)
                self.assertEqual(len(cities), len(set(cities)), "a city appears twice on one line")
                ends = [e.strip() for e in re.split(r"[–-](?=[A-Z])", name)]
                if len(ends) == 2:
                    self.assertEqual({cities[0], cities[-1]}, set(ends), "line name does not match its end cities")

    def test_coordinates_when_present(self):
        """Coordinates are optional (filled once by rail_stations.py) but must be right when given."""
        all_st = [(c, s) for c, sts in self.stations.items() for s in sts]
        have = [(c, s, coords(s)) for c, s in all_st if "@" in s]
        if not have:
            h.warn("data/israel-rail.md has no station coordinates yet (run scripts/rail_stations.py once)")
            return
        bad = [s for c, s, xy in have if not xy or not (ISRAEL[0] <= xy[0] <= ISRAEL[1] and ISRAEL[2] <= xy[1] <= ISRAEL[3])]
        self.assertEqual(bad, [], "station coordinates outside Israel or malformed")
        metres = h.load("office_distance").metres
        far = []
        for city, sts in self.stations.items():
            pts = [(s, coords(s)) for s in sts if coords(s)]
            for i in range(len(pts)):
                for j in range(i + 1, len(pts)):
                    if metres(pts[i][1], pts[j][1]) > 25000:
                        far.append(f"{city}: {pts[i][0]} / {pts[j][0]}")
        self.assertEqual(far, [], "stations of one city more than 25 km apart: a lookup probably found the wrong place")
        without = len(all_st) - len(have)
        if without:
            h.warn(f"{without} stations in data/israel-rail.md have no coordinates")
        dup = {}
        for c, s, xy in have:
            dup.setdefault(xy, []).append(s.split("@")[0].strip())
        same = [v for v in dup.values() if len(v) > 1]
        self.assertEqual(same, [], "different stations with the exact same coordinates")

    def test_scripts_read_the_same_stations(self):
        ods = h.load("office_distance").data_stations(RAIL)
        mine = [(s.split("@")[0].strip(), coords(s)) for sts in self.stations.values() for s in sts if coords(s)]
        self.assertEqual(sorted((s["name"], (s["lat"], s["lon"])) for s in ods), sorted(mine))
        self.assertEqual(h.load("rail_reach").load(RAIL), self.lines)


class CompanyDataTest(unittest.TestCase):
    def test_israel_companies_json_valid(self):
        p = os.path.join(h.DATA, "israel-companies.json")
        self.assertTrue(os.path.isfile(p))
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        self.assertIsInstance(data, dict)
        fc = h.load("fetch_careers")
        entries = {k: v for k, v in data.items() if not k.startswith("_")}
        self.assertGreaterEqual(len(entries), 10)
        for name, info in entries.items():
            with self.subTest(company=name):
                self.assertIsInstance(info, dict)
                self.assertTrue(info.get("cities") or info.get("default_mode") or info.get("ats"), "empty company entry")
                if isinstance(info.get("ats"), dict):
                    self.assertIn((info["ats"].get("ats") or "").lower(), fc.PREFIX)
                    self.assertTrue(info["ats"].get("id"))


class MatchTermsTest(unittest.TestCase):
    """Match levels are High / Medium / Low everywhere; only the migration script knows the old names."""
    OLD = re.compile(r"Apply-Pending|\bMaybe\b|\bSkip\b|(?i:apply / maybe)|\bApply (?:rows?|postings)\b|\*\*Apply|(?i:skip[- ]hint|seen-skip)")

    def test_docs_use_the_match_levels(self):
        for name in ("SKILL.md", "README.md"):
            with self.subTest(file=name):
                lines = h.read(os.path.join(h.SKILL, name)).splitlines()
                self.assertEqual([n for n, line in enumerate(lines, 1) if self.OLD.search(line)], [],
                                 "old match names on these lines: use High / Medium / Low")

    def test_match_names_are_migrated_before_pages_are_rebuilt(self):
        doc = h.read(os.path.join(h.SKILL, "SKILL.md")).split("## 8. Upgrades and migrations")[1]
        self.assertLess(doc.index("migrate_match_names.py"), doc.index("build_results_page.py"),
                        "the page builders stop on the old names, so that migration comes first")

    def test_scripts_do_not_use_the_old_names(self):
        old = re.compile(r"Apply-Pending|\bMaybe\b|[\"']Apply[\"']|[\"']Skip[\"']|Seen \(Skip\)|(?i:skip[- ]hint|seen-skip)")
        for name in sorted(os.listdir(h.SCRIPTS)):
            if name.endswith(".py") and name != "migrate_match_names.py":
                with self.subTest(script=name):
                    self.assertIsNone(old.search(h.read(os.path.join(h.SCRIPTS, name))))

    def test_report_summary_shows_the_match_levels(self):
        src = h.read(os.path.join(h.SCRIPTS, "build_index.py"))
        pills = re.findall(r'<span class="pill[^>]*>\$\{[^}]*\} ([^<]+)</span>', src)
        self.assertEqual(pills, ["High", "High \\u00b7 check days", "Medium", "Low", "Low in earlier runs"])


def keys_read_by_scripts():
    keys = set()
    for f in os.listdir(h.SCRIPTS):
        if not f.endswith(".py"):
            continue
        src = h.read(os.path.join(h.SCRIPTS, f))
        keys |= set(re.findall(r"\bcfg\.get\(\s*[\"'](\w+)[\"']", src))
        keys |= set(re.findall(r"\bcfg\[\s*[\"'](\w+)[\"']\s*\]", src))
        keys |= set(re.findall(r"config_value\([^,()]+,\s*[\"'](\w+)[\"']", src))
        for tup in re.findall(r"for \w+ in \(([^)]*)\)\s*for \w+ in config_value", src):
            keys |= set(re.findall(r"[\"'](\w+)[\"']", tup))
        if "load_searches" in src:
            keys.add("searches")
        if "load_companies" in src:
            keys.add("companies")
    return keys


class ConfigExampleTest(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(h.SKILL, "config.example.md")
        self.cfg = h.load("triage_prefilter").parse_config(h.read(self.path))

    def test_has_every_key_the_scripts_read(self):
        need = keys_read_by_scripts() | {"name", "city", "phone", "email", "linkedin", "jobs_folder", "master"}
        self.assertEqual(sorted(need - set(self.cfg)), [], "config.example.md lacks keys the scripts read")

    def test_values_are_placeholders(self):
        self.assertIn("example", (self.cfg.get("email") or "").lower())
        self.assertIn("example", (self.cfg.get("linkedin") or "").lower())
        self.assertIn("example", (self.cfg.get("name") or "").lower())
        self.assertTrue(set(re.sub(r"\D", "", self.cfg.get("phone") or "")[-7:]) <= {"0"}, "phone must be all zeros")

    def test_searches_block_is_valid(self):
        check_searches(self, self.path, required=True)

    def test_companies_block_is_valid(self):
        check_companies(self, self.path, required=True)


def check_searches(tc, path, required):
    cp = h.load("crawl_postings")
    saved = cp.load_searches(path)
    if required:
        tc.assertTrue(saved, "no saved searches")
    names = [s["name"] for s in saved]
    tc.assertEqual(len(names), len(set(n.lower() for n in names)), "two saved searches share a name")
    for s in saved:
        with tc.subTest(search=s["name"]):
            unknown = set(s) - cp.SEARCH_KEYS - {"name"}
            tc.assertEqual(unknown, set(), "unknown keys in a saved search")
            if s.get("jobage"):
                tc.assertIn(s["jobage"], {"1", "7", "14", "30"})
            if s.get("worktype"):
                tc.assertIn(s["worktype"].lower(), {"onsite", "remote", "hybrid"})
            if s.get("distance"):
                float(s["distance"])
            tc.assertTrue(s.get("location") or s.get("geoid") or s.get("url"), "needs a location, geoid or url")
            args = type("A", (), {k: None for k in ("url", "keywords", "location", "geoid", "jobage", "worktype", "distance")})()
            f = cp.filters(args, s)
            tc.assertTrue(f.get("location") or f.get("geoId"))


def check_companies(tc, path, required):
    fc = h.load("fetch_careers")
    comps = fc.load_companies(path)
    if required:
        tc.assertTrue(comps, "no companies")
    for c in comps:
        with tc.subTest(company=c.get("name", "?")):
            tc.assertTrue(c.get("name"))
            tc.assertIn((c.get("ats") or "").lower(), fc.PREFIX)
            tc.assertTrue(c.get("id"))
            if c.get("ats", "").lower() == "comeet":
                tc.assertTrue(c.get("token"), "comeet needs a token")


class PersonalConfigTest(unittest.TestCase):
    """The user's own config: shape only, values are never printed."""

    def setUp(self):
        self.path, self.cfg = h.personal_config()
        if not self.path:
            self.skipTest("no personal config found (set JOBKIT_CONFIG to check one)")

    def test_required_fields(self):
        missing = [k for k in ("name", "city", "email", "phone", "master") if not self.cfg.get(k)]
        self.assertEqual(missing, [])

    def test_master_exists(self):
        jf = h.jobs_folder()
        self.assertTrue(os.path.isfile(os.path.join(jf, self.cfg["master"])), "the master resume named in the config is missing")

    def test_numbers_are_numbers(self):
        for k in ("max_office_days", "max_office_days_train", "years_experience", "page_limit"):
            v = self.cfg.get(k)
            if v not in (None, "", []):
                with self.subTest(field=k):
                    self.assertTrue(str(v).isdigit(), f"{k} must be a whole number")
        for k in ("max_office_days", "max_office_days_train"):
            if str(self.cfg.get(k, "")).isdigit():
                self.assertLessEqual(int(self.cfg[k]), 5)

    def test_lists_are_lists(self):
        for k in ("nearby_cities", "train_cities", "target_titles", "work_mode", "dealbreakers"):
            if k in self.cfg and self.cfg[k] != "":
                with self.subTest(field=k):
                    self.assertIsInstance(self.cfg[k], list, f"{k} should be a [list]")

    def test_train_cities_are_on_the_rail_data(self):
        stations, _ = rail_sections()
        place = h.load("triage_prefilter").place
        known = {place(c) for c in stations}
        unknown = [c for c in self.cfg.get("train_cities") or [] if place(c) not in known]
        if unknown:
            h.warn(f"{len(unknown)} train_cities are not in data/israel-rail.md (spelling, or a city without a station)")

    def test_saved_searches(self):
        check_searches(self, self.path, required=False)

    def test_companies(self):
        check_companies(self, self.path, required=False)

    def test_notes_use_the_match_levels(self):
        """Notes are free text that the migration leaves alone, so an old name here is a warning."""
        old = re.compile(r"Apply-Pending|\bMaybe\b|auto-Skip|skip-hint|seen-skip")
        lines = [n for n, line in enumerate(h.read(self.path).splitlines(), 1) if old.search(line)]
        if lines:
            h.warn(f"the config uses old match names on line(s) {', '.join(map(str, lines))}; use High / Medium / Low")


class DocsTest(unittest.TestCase):
    def test_scripts_named_in_docs_exist(self):
        for doc in ("SKILL.md", "README.md"):
            named = set(re.findall(r"scripts/(\w+\.py)", h.read(os.path.join(h.SKILL, doc))))
            with self.subTest(doc=doc):
                self.assertEqual(sorted(n for n in named if not os.path.isfile(os.path.join(h.SCRIPTS, n))), [])

    def test_reviewer_files_match_the_skill(self):
        folder = os.path.join(h.SKILL, "reviewers")
        named = set(re.findall(r"`reviewers/([\w.-]+\.md)`", h.read(os.path.join(h.SKILL, "SKILL.md"))))
        self.assertEqual(named, set(os.listdir(folder)))
        self.assertEqual(sorted(n[0] for n in named if n[0].isdigit()), list("123456"))
        scored = re.findall(r"\b([A-F]) \((\d+)\)", "".join(h.read(os.path.join(folder, n)) for n in named))
        weights = dict(re.findall(r"(?m)^- \*\*([A-F])\. [^(]*\((\d+)\)", h.read(os.path.join(h.SKILL, "SKILL.md"))))
        self.assertEqual((sorted(scored), len(weights)), (sorted(weights.items()), 6), "each category is scored by one reviewer, at its weight")

    def test_every_script_is_in_the_readme(self):
        readme = h.read(os.path.join(h.SKILL, "README.md"))
        missing = [f for f in os.listdir(h.SCRIPTS) if f.endswith(".py") and not f.startswith("_") and f"scripts/{f}" not in readme]
        self.assertEqual(missing, [], "add these scripts to the README table")

    def test_skill_md_frontmatter(self):
        text = h.read(os.path.join(h.SKILL, "SKILL.md"))
        m = re.match(r"^---\n(.*?)\n---\n", text.replace("\r\n", "\n"), re.S)
        self.assertTrue(m, "SKILL.md must start with --- frontmatter")
        self.assertRegex(m.group(1), r"(?m)^name:\s*[\"']?job-kit[\"']?\s*$")
        self.assertRegex(m.group(1), r"(?m)^description:\s*\S")

    def test_scripts_show_help(self):
        """Each script starts on its own, in a real process: imports resolve and the arguments parse."""
        def run(f):
            return subprocess.run([sys.executable, os.path.join(h.SCRIPTS, f), "--help"], capture_output=True,
                                  text=True, timeout=60, env=h.subprocess_env(), encoding="utf-8")
        scripts = sorted(f for f in os.listdir(h.SCRIPTS) if f.endswith(".py"))
        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:
            for f, r in zip(scripts, pool.map(run, scripts)):
                with self.subTest(script=f):
                    self.assertEqual(r.returncode, 0, r.stderr[-500:])


class TriageResultsTest(unittest.TestCase):
    """Real Triage result folders (prefilter.json, verdicts.json, jobs.html, postings)."""

    def setUp(self):
        self.dirs = h.result_dirs()
        if not self.dirs:
            self.skipTest("no Triage results found (set JOBKIT_RESULTS to check a folder)")

    def each(self):
        for d in self.dirs:
            pf = json.load(open(os.path.join(d, "prefilter.json"), encoding="utf-8"))
            yield d, os.path.basename(d.rstrip("/\\")), pf

    def test_prefilter(self):
        for d, label, pf in self.each():
            with self.subTest(run=label):
                rows = pf["rows"]
                if label != "_all":
                    self.assertEqual(len(rows) + pf["duplicates_dropped"] + pf.get("reposts_merged", 0), pf["read"],
                                     "rows + duplicates + reposts should equal files read")
                ids = [r["id"] for r in rows]
                self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [], "duplicate job IDs")
                old = sorted({f for r in rows for f in NEWER_FIELDS - set(r)})
                if old:
                    h.warn(f"{label}: made by an older version of the skill (no {', '.join(old)}); rerun Triage to refresh it")
                for r in rows:
                    self.assertEqual(sorted(ROW_FIELDS - set(r)), [], f"row {r.get('id')} lacks fields")
                    self.assertIn(r["status"], STATUSES, r["id"])
                    if "commute" in r:
                        self.assertIn(r["commute"], {"near", "train", "far"}, r["id"])
                    self.assertLessEqual(r["matched"], r["required"], r["id"])
                    self.assertTrue(r["title"] and r["company"], f"row {r['id']} has no title or company")
                    if r["link"]:
                        self.assertTrue(https_url(r["link"]), f"row {r['id']} link is not a clean https URL")
                        self.assertNotRegex(r["link"], r"[?&](trackingId|refId|trk|eBP)=", f"row {r['id']} link keeps tracking")
                    else:
                        h.warn(f"{label}: row {r['id']} has no link")

    def test_verdicts(self):
        for d, label, pf in self.each():
            p = os.path.join(d, "verdicts.json")
            if not os.path.exists(p):
                h.warn(f"{label}: no verdicts.json (not ranked yet)")
                continue
            ver = json.load(open(p, encoding="utf-8"))
            ids = {r["id"] for r in pf["rows"]}
            with self.subTest(run=label):
                self.assertEqual(sorted(set(ver) - ids), [], "verdicts for job IDs that are not in prefilter.json")
                for jid, v in ver.items():
                    self.assertIn(v.get("verdict"), VERDICTS, jid)
                    self.assertTrue(isinstance(v.get("reason"), str) and v["reason"].strip(), f"{jid} has no reason")
                    o = v.get("office")
                    if o and o.get("status") == "ok":
                        self.assertIsInstance(o.get("walk_m"), (int, float), jid)
                        self.assertTrue(o.get("station"), jid)
                    if v["verdict"] in ("High", "Medium"):
                        for k in ("strengths", "gaps") + (("question",) if v["verdict"] == "Medium" else ()):
                            if not v.get(k):
                                h.warn(f"{label}: {v['verdict']} row {jid} has no {k}")
                unranked = [r["id"] for r in pf["rows"] if r["status"] in ("review", "low-hint") and r["id"] not in ver]
                if unranked:
                    h.warn(f"{label}: {len(unranked)} rows to rank have no verdict")

    def test_addresses(self):
        for d, label, pf in self.each():
            p = os.path.join(d, "addresses.json")
            if os.path.exists(p):
                with self.subTest(run=label):
                    a = json.load(open(p, encoding="utf-8"))
                    self.assertIsInstance(a, dict)
                    self.assertEqual(sorted(set(a) - {r["id"] for r in pf["rows"]}), [], "addresses for unknown job IDs")
                    self.assertTrue(all(isinstance(v, str) and v.strip() for v in a.values()))

    def test_shortlist_page(self):
        for d, label, pf in self.each():
            p = os.path.join(d, "jobs.html")
            if not os.path.exists(p):
                p = os.path.join(d, "shortlist.html")
            with self.subTest(run=label):
                self.assertTrue(os.path.exists(p), "no jobs.html next to prefilter.json")
                html = h.read(p)
                self.assertEqual(h.network_loads(html), [], "the page loads something from the network")
                _, data = h.page_data(html)
                self.assertIsNotNone(data, "page has no embedded data")
                self.assertEqual(len(data["rows"]), len(pf["rows"]), "page rows differ from prefilter.json: rebuild the page")
                self.assertEqual(html.lower().count("</script"), 1, "posting text broke out of the script block")
                bad = [r["id"] for r in data["rows"] if r.get("link") and not https_url(r["link"])]
                self.assertEqual(bad, [])

    def test_postings(self):
        tp = h.load("triage_prefilter")
        for d, label, pf in self.each():
            pdir = os.path.join(d, "postings")
            if not os.path.isdir(pdir):
                continue
            with self.subTest(run=label):
                bad = []
                for f in os.listdir(pdir):
                    if f.endswith(".md"):
                        p = tp.parse_posting(os.path.join(pdir, f))
                        if not (p["title"] and p["company"] and p["id"] and (not p["link"] or https_url(p["link"]))):
                            bad.append(f)
                self.assertEqual(bad, [], "posting files missing a title, company, ID or clean link")
                files = {r["file"] for r in pf["rows"]}
                missing = [f for f in files if not os.path.isfile(os.path.join(pdir, f))]
                self.assertEqual(missing, [], "prefilter rows whose posting file is gone")


if __name__ == "__main__":
    unittest.main()
