"""Privacy checks for the whole repository: every skill folder and the docs.

The repository is public. Two kinds of checks run over every file git would publish:

1. Generic patterns that look personal whatever the owner is: real email addresses, phone numbers,
   LinkedIn profiles and home-folder paths.
2. Private terms: names, employers, cities, phone numbers or project names you never want here. They
   are read at run time from a file outside the repository (see private_terms_path()) and never
   printed in full. Without that file only the generic checks run, which is what CI does.

Skill-specific checks (a skill's own config values, its zip) stay in that skill's tests/ folder.
"""
import os, re, subprocess, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

TEXT_EXT = (".md", ".py", ".html", ".txt", ".json", ".css", ".js", ".yml", ".yaml", ".cfg", ".toml",
            ".gitignore", ".sh", ".ps1", ".csv", ".jsonl", ".patch", ".xml", ".svg")
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", "private"}
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "anthropic.com"}
PLACEHOLDER_USERS = {"name", "user", "username", "you", "me", "example", "runner", "<user>", "<name>", "path"}

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
PHONE = re.compile(r"(?<![\d.])(?:\+972[- ]?|0)5\d[- ]?\d{3}[- ]?\d{4}(?![\d.])")
LINKEDIN = re.compile(r"linkedin\.com/in/([A-Za-z0-9_%-]+)", re.I)
USER_PATH = re.compile(r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/home/|/Users/)([A-Za-z0-9._-]+)")

# File names that hold private data wherever they show up. They must never be published.
PRIVATE_NAMES = [r"private-terms.*\.txt", r".*\.config\.md", r"\.env(\..*)?", r".*\.(pem|key)"]
ALLOWED_PRIVATE_NAMES = {"config.example.md"}

# Public reference data that lists organizations by name, unrelated to the owner. A private term that
# names an organization (a past employer, say) matches there without revealing any link to the owner,
# so these files skip the private-terms check only. The generic checks still run on them.
PUBLIC_DATA_FILES = {"job-kit/data/israel-companies.json"}


def mask(value):
    v = str(value)
    return (v[:2] + "***" if len(v) > 4 else "***") + f" ({len(v)} chars)"


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def published_files():
    """Files git would publish (tracked plus untracked, not ignored), relative with '/'.
    Without git, every file under the repository except caches and private/."""
    try:
        r = subprocess.run(["git", "-C", REPO, "ls-files", "-co", "--exclude-standard"],
                           capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return sorted(f for f in r.stdout.splitlines() if f and os.path.isfile(os.path.join(REPO, f)))
    except (OSError, subprocess.SubprocessError):
        pass
    out = []
    for d, dirs, files in os.walk(REPO):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        out += [os.path.relpath(os.path.join(d, f), REPO).replace(os.sep, "/") for f in files]
    return sorted(out)


def texts():
    out = []
    for rel in published_files():
        if rel.endswith(TEXT_EXT) or "." not in os.path.basename(rel):
            out.append((rel, read(os.path.join(REPO, rel))))
    return out


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def private_terms_path():
    """PRIVATE_TERMS (a path, or "none"), else private-terms.txt next to the repository folder,
    else ~/.config/skills-and-tools/private-terms.txt."""
    v = os.environ.get("PRIVATE_TERMS", "")
    if v.lower() == "none":
        return None
    if v:
        return v if os.path.isfile(v) else None
    for c in (os.path.join(REPO, "..", "private-terms.txt"),
              os.path.join(os.path.expanduser("~"), ".config", "skills-and-tools", "private-terms.txt")):
        if os.path.isfile(c):
            return os.path.abspath(c)
    return None


def term_pattern(term):
    """A word-bounded, case-insensitive pattern. Phone-like terms match with any separators."""
    digits = re.sub(r"\D", "", term)
    if len(digits) >= 7 and len(digits) >= len(term.replace(" ", "")) - 3:
        return re.compile(r"\D?".join(digits[-9:]))
    words = re.findall(r"[^\W_]+", term)
    if not words:
        return None
    return re.compile(r"(?<![^\W_])" + r"[\W_]*".join(map(re.escape, words)) + r"(?![^\W_])", re.I)


def private_terms(path):
    """One term per line; '#' starts a comment; terms shorter than 3 characters are ignored."""
    out = []
    for line in read(path).splitlines():
        t = line.split("#", 1)[0].strip()
        if len(t) >= 3:
            rx = term_pattern(t)
            if rx:
                out.append((t, rx))
    return out


class GenericPatternsTest(unittest.TestCase):
    """Things that look personal whatever the private terms say."""

    def scan(self, rx, ok):
        hits = []
        for rel, text in texts():
            for m in rx.finditer(text):
                if not ok(m):
                    hits.append(f"{rel}:{line_of(text, m.start())} {mask(m.group(0))}")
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


class PrivateFilesTest(unittest.TestCase):
    def test_no_private_files_published(self):
        found = [f for f in published_files()
                 if os.path.basename(f) not in ALLOWED_PRIVATE_NAMES
                 and any(re.fullmatch(p, os.path.basename(f), re.I) for p in PRIVATE_NAMES)]
        self.assertEqual(found, [], "private files would be published: move them out or add them to .gitignore")

    def test_nothing_under_private_is_tracked(self):
        """private/ is a separate repository; `git add -f` can still stage it, so check the index."""
        try:
            r = subprocess.run(["git", "-C", REPO, "ls-files", "--", "private"],
                               capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            self.skipTest("git is not available")
        if r.returncode != 0:
            self.skipTest("not a git checkout")
        self.assertEqual(r.stdout.split(), [],
                         "files under private/ are tracked here: remove them with `git rm -r --cached private`")

    def test_private_terms_file_is_outside_the_repo(self):
        p = private_terms_path()
        if not p:
            self.skipTest("no private terms file")
        real, repo = os.path.realpath(p), os.path.realpath(REPO)
        self.assertFalse(real.startswith(repo + os.sep), "keep the private terms file outside the repository")


class PrivateTermsTest(unittest.TestCase):
    """Terms from the local private terms file must not appear in any published file."""

    def test_private_terms_do_not_leak(self):
        p = private_terms_path()
        if not p:
            self.skipTest("no private terms file (set PRIVATE_TERMS to check one)")
        terms = private_terms(p)
        self.assertTrue(terms, "the private terms file is empty")
        self.assertEqual(term_hits(texts(), terms), [])

    def test_public_data_files_skip_only_this_check(self):
        terms = [("Example Org", term_pattern("Example Org"))]
        files = [("job-kit/data/israel-companies.json", '{"name": "Example Org"}'),
                 ("job-kit/SKILL.md", "I worked at Example Org.")]
        self.assertEqual(term_hits(files, terms), ["job-kit/SKILL.md:1 has a private term Ex*** (11 chars)"])

    def test_public_data_files_exist(self):
        """An exemption for a file that was moved or deleted would silently cover a new file later."""
        missing = sorted(PUBLIC_DATA_FILES - set(published_files()))
        self.assertEqual(missing, [], "remove these from PUBLIC_DATA_FILES or fix their paths")


def term_hits(files, terms):
    """Private-term matches in (relative path, text) pairs, skipping PUBLIC_DATA_FILES."""
    hits = []
    for rel, text in files:
        if rel in PUBLIC_DATA_FILES:
            continue
        for term, rx in terms:
            m = rx.search(text)
            if m:
                hits.append(f"{rel}:{line_of(text, m.start())} has a private term {mask(term)}")
    return hits


class DetectorTest(unittest.TestCase):
    """The detectors catch what they should (synthetic values only)."""

    def test_generic_patterns(self):
        self.assertTrue(EMAIL.search("write to dana.k" + "@" + "gmail.com"))
        self.assertTrue(PHONE.search("call 05" + "2-123-4567") and PHONE.search("+972-5" + "2-123-4567"))
        self.assertFalse(PHONE.search("job 4495548012"))
        self.assertEqual(LINKEDIN.search("linkedin.com/" + "in/dana-k-123").group(1), "dana-k-123")
        self.assertEqual(USER_PATH.search("C:" + "\\Users\\danak\\Notes").group(1), "danak")

    def test_term_patterns(self):
        name, city, phone = term_pattern("Dana Kfirov"), term_pattern("Rishon LeZion"), term_pattern("05" + "2-123-4567")
        self.assertTrue(name.search("by dana  kfirov"))
        self.assertFalse(name.search("Danakfirovich"))
        self.assertTrue(city.search("lives in Rishon-LeZion"))
        self.assertTrue(phone.search("tel 05" + "21234567"))
        self.assertTrue(term_pattern("Widget").search("a WIDGET app"))
        self.assertFalse(term_pattern("Widget").search("widgets"))
        self.assertIsNone(term_pattern("---"))


if __name__ == "__main__":
    unittest.main()
