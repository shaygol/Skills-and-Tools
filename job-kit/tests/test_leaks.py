"""Leak checks: no personal data or personal results in the skill folder, the git repository or the
packaged zip, and .gitignore covers every file the skill writes for a user.

The generic checks run everywhere. The personal checks read the real config (see helpers.py) at run
time to learn what to look for; nothing personal is stored in this file or printed in full.
"""
import functools, os, re, subprocess, unittest, zipfile

import helpers as h

TEXT_EXT = (".md", ".py", ".html", ".txt", ".json", ".css", ".js", ".yml", ".yaml", ".cfg", ".toml", ".gitignore")
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "anthropic.com"}
PLACEHOLDER_USERS = {"name", "user", "username", "you", "me", "example", "runner", "<user>", "<name>", "path"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
PHONE = re.compile(r"(?<![\d.])(?:\+972[- ]?|0)5\d[- ]?\d{3}[- ]?\d{4}(?![\d.])")
LINKEDIN = re.compile(r"linkedin\.com/in/([A-Za-z0-9_%-]+)", re.I)
USER_PATH = re.compile(r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/home/|/Users/)([A-Za-z0-9._-]+)")


@functools.lru_cache(maxsize=None)
def texts():
    """(where, relative path, text) for every text file of the skill folder and of the zip."""
    out = []
    for rel in h.skill_files():
        if rel.endswith(TEXT_EXT) or "." not in os.path.basename(rel):
            out.append(("skill folder", rel, h.read(os.path.join(h.SKILL, rel))))
    z = zip_files()
    if z:
        zp, prefix, names = z
        with zipfile.ZipFile(zp) as zf:
            for n in names:
                if n.endswith(TEXT_EXT):
                    out.append(("zip", n[len(prefix):], zf.read(n).decode("utf-8", "replace")))
    return out


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def zip_files():
    zp = h.zip_path()
    if not zp:
        return None
    with zipfile.ZipFile(zp) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
    prefix = os.path.commonprefix(names)
    prefix = prefix[:prefix.rfind("/") + 1] if "/" in prefix else ""
    return zp, prefix, names


class GitignoreTest(unittest.TestCase):
    def setUp(self):
        self.patterns = h.gitignore_patterns(os.path.join(h.SKILL, ".gitignore"))

    def test_personal_paths_are_ignored(self):
        missing = [p for p in h.PERSONAL_PATHS if not h.ignored(p, self.patterns)]
        self.assertEqual(missing, [], "add these to job-kit/.gitignore")

    def test_skill_files_are_not_ignored(self):
        hidden = [r for r in h.skill_files() if h.ignored(r, self.patterns)]
        self.assertEqual(hidden, [], ".gitignore hides files that belong to the skill")

    def test_git_tracks_nothing_personal(self):
        try:
            r = subprocess.run(["git", "-C", h.SKILL, "ls-files"], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            self.skipTest("git is not installed")
        if r.returncode != 0:
            self.skipTest("the skill folder is not in a git repository")
        tracked = [t for t in r.stdout.splitlines() if t]
        self.assertEqual([t for t in tracked if h.is_personal_path(t)], [], "personal files are committed")
        cache = [t for t in tracked if "__pycache__/" in t or t.endswith((".pyc", ".pyo"))]
        self.assertEqual(cache, [], "Python cache files are committed: git rm -r --cached them")
        ign = subprocess.run(["git", "-C", h.SKILL, "ls-files", "-ci", "--exclude-standard"],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(ign.stdout.split(), [], "tracked files that .gitignore says to ignore")


class PersonalFilesTest(unittest.TestCase):
    def test_no_personal_files_in_skill_folder(self):
        found = [r for r in h.skill_files() if h.is_personal_path(r)]
        self.assertEqual(found, [], "personal files belong in the jobs folder (or private/), not the skill folder")

    def test_no_personal_files_in_zip(self):
        z = zip_files()
        if not z:
            self.skipTest("no job-kit.zip found")
        _, prefix, names = z
        rels = [n[len(prefix):] for n in names]
        self.assertEqual([r for r in rels if h.is_personal_path(r) or r.startswith("private/")], [])
        self.assertEqual([r for r in rels if "__pycache__/" in r or r.endswith(".pyc")], [], "Python caches in the zip")

    def test_zip_matches_skill_folder(self):
        z = zip_files()
        if not z:
            self.skipTest("no job-kit.zip found")
        zp, prefix, names = z
        rels = {n[len(prefix):]: n for n in names if not n[len(prefix):].startswith("tests/")}
        mine = [r for r in h.skill_files(include_tests=False) if r != ".gitignore"]
        self.assertEqual(sorted(set(mine) - set(rels)), [], f"in the skill folder but not in {os.path.basename(zp)}: rebuild the zip")
        self.assertEqual(sorted(set(rels) - set(mine) - {".gitignore"}), [], f"in {os.path.basename(zp)} but not in the skill folder")
        with zipfile.ZipFile(zp) as zf:
            norm = lambda b: b.replace(b"\r\n", b"\n")
            stale = [r for r in mine if r in rels and
                     norm(zf.read(rels[r])) != norm(open(os.path.join(h.SKILL, r), "rb").read())]
        self.assertEqual(stale, [], f"{os.path.basename(zp)} has older copies: rebuild the zip")


class GenericPatternsTest(unittest.TestCase):
    """Things that look personal whatever the config says."""

    def scan(self, rx, ok):
        hits = []
        for where, rel, text in texts():
            for m in rx.finditer(text):
                if not ok(m):
                    hits.append(f"{where}: {rel}:{line_of(text, m.start())} {h.mask(m.group(0))}")
        return hits

    def test_no_real_email(self):
        self.assertEqual(self.scan(EMAIL, lambda m: m.group(1).lower() in ALLOWED_EMAIL_DOMAINS
                                   or m.group(1).lower().endswith((".example", ".test", ".invalid", ".py"))), [])

    def test_no_real_phone(self):
        self.assertEqual(self.scan(PHONE, lambda m: set(re.sub(r"\D", "", m.group(0))[-7:]) <= {"0"}), [])

    def test_no_real_linkedin_profile(self):
        self.assertEqual(self.scan(LINKEDIN, lambda m: "example" in m.group(1).lower()), [])

    def test_no_user_home_paths(self):
        self.assertEqual(self.scan(USER_PATH, lambda m: m.group(1).lower() in PLACEHOLDER_USERS
                                   or m.group(1).startswith("<")), [])


def personal_needles(cfg):
    """(field, compiled pattern, raw value, allowed files) from the real config."""
    out = []

    def add(field, value, rx=None, allow=()):
        value = (value or "").strip()
        if len(value) >= 3:
            out.append((field, rx or re.compile(r"(?<![A-Za-z0-9])" + re.escape(value) + r"(?![A-Za-z0-9])", re.I), value, allow))

    name = cfg.get("name") or ""
    add("name", name)
    for part in re.findall(r"[^\W\d_]{3,}", name):
        add("name part", part)
    add("email", cfg.get("email"))
    digits = re.sub(r"\D", "", cfg.get("phone") or "")
    if len(digits) >= 9:
        add("phone", digits, re.compile(r"\D?".join(digits[-9:])))
    li = cfg.get("linkedin") or ""
    add("linkedin", li)
    m = re.search(r"/in/([^/?#\s]+)", li)
    if m:
        add("linkedin id", m.group(1))
    gh = cfg.get("github") or ""
    add("github", gh)
    m = re.search(r"github\.com/([^/?#\s]+)", gh)
    if m:
        add("github user", m.group(1))
    city = cfg.get("city") or ""
    words = re.findall(r"[^\W\d_]+", city)
    if words:
        # the home city may appear in generic data (station lists), nowhere else
        add("home city", city, re.compile(r"(?<![^\W\d_])" + r"[\W_]*".join(map(re.escape, words)) + r"(?![^\W\d_])", re.I),
            allow=("data/",))
    jf = cfg.get("jobs_folder") or ""
    add("jobs folder path", jf)
    m = re.search(r"(?:Users|home)[\\/]+([^\\/]+)", jf)
    if m:
        add("user name in paths", m.group(1))
    title = cfg.get("current_title_line") or ""
    add("current title line", title)
    m = re.search(r",\s*([^(,]+?)\s*(\(|$)", title)
    if m:
        add("employer", m.group(1))
    return out


class PersonalValuesTest(unittest.TestCase):
    """Values from the real config must not appear anywhere in the skill or the zip."""

    def test_config_values_do_not_leak(self):
        path, cfg = h.personal_config()
        if not path:
            self.skipTest("no personal config found (set JOBKIT_CONFIG to check one)")
        needles = personal_needles(cfg)
        self.assertTrue(needles, "the config has no identity fields to check (name, email, phone...)")
        hits = []
        for where, rel, text in texts():
            for field, rx, value, allow in needles:
                if rel.startswith(allow) if allow else False:
                    continue
                m = rx.search(text)
                if m:
                    hits.append(f"{where}: {rel}:{line_of(text, m.start())} has your {field} {h.mask(value)}")
        self.assertEqual(hits, [])

    def test_nearby_cities(self):
        """Cities near home hint at where the user lives. A warning, since big cities show up in examples."""
        path, cfg = h.personal_config()
        if not path:
            self.skipTest("no personal config found")
        for c in cfg.get("nearby_cities") or []:
            words = re.findall(r"[^\W\d_]+", c)
            if not words:
                continue
            rx = re.compile(r"(?<![^\W\d_])" + r"[\W_]*".join(map(re.escape, words)) + r"(?![^\W\d_])", re.I)
            for where, rel, text in texts():
                m = None if rel.startswith("data/") else rx.search(text)
                if m:
                    h.warn(f"{where}: {rel}:{line_of(text, m.start())} names one of your nearby_cities {h.mask(c)}")

    def test_real_config_is_outside_the_skill(self):
        path, _ = h.personal_config()
        if not path:
            self.skipTest("no personal config found")
        real, skill = os.path.realpath(path), os.path.realpath(h.SKILL)
        inside = real.startswith(skill + os.sep) and not real.startswith(os.path.join(skill, "private") + os.sep)
        self.assertFalse(inside, "the personal config must live outside the skill folder (or in private/)")


class DetectorTest(unittest.TestCase):
    """The detectors themselves catch what they should (synthetic values only)."""

    def test_generic_patterns(self):
        self.assertTrue(EMAIL.search("write to dana.k" + "@" + "gmail.com"))
        self.assertTrue(PHONE.search("call 05" + "2-123-4567") and PHONE.search("+972-5" + "2-123-4567"))
        self.assertFalse(PHONE.search("job 4495548012"))
        self.assertEqual(LINKEDIN.search("linkedin.com/" + "in/dana-k-123").group(1), "dana-k-123")
        self.assertEqual(USER_PATH.search("C:" + "\\Users\\danak\\Jobs").group(1), "danak")

    def test_personal_needles(self):
        cfg = {"name": "Dana Kfirov", "email": "dana@mail.test", "phone": "05" + "2-123-4567", "city": "Rishon LeZion",
               "linkedin": "https://www.linkedin.com/" + "in/dana-k-1/", "jobs_folder": "C:" + "\\Users\\danak\\Jobs",
               "current_title_line": "Staff Engineer, Widget Corp (Senior until 2024)"}
        needles = personal_needles(cfg)
        hit = lambda text: sorted({f for f, rx, v, allow in needles if rx.search(text)})
        self.assertEqual(hit("Built by kfirov"), ["name part"])
        self.assertEqual(hit("tel 05" + "21234567"), ["phone"])
        self.assertEqual(hit("lives in Rishon-LeZion"), ["home city"])
        self.assertEqual(hit("worked at Widget Corp"), ["employer"])
        self.assertIn("user name in paths", hit("/mnt/c/" + "Users/danak/x"))
        self.assertEqual(hit("Dana's resume")[:1], ["name part"])
        self.assertEqual(hit("a generic sentence about trains"), [])

    def test_gitignore_matcher(self):
        pats = ["private/", "/Resume*", "*.pdf", "crawl-state*.json"]
        self.assertTrue(h.ignored("private/a.md", pats))
        self.assertTrue(h.ignored("Resume - X.md", pats))
        self.assertFalse(h.ignored("templates/Resume.md", pats))
        self.assertTrue(h.ignored("a/b/c.pdf", pats))
        self.assertTrue(h.ignored("x/crawl-state-swe.json", pats))
        self.assertFalse(h.ignored("scripts/crawl_postings.py", pats))


if __name__ == "__main__":
    unittest.main()
