"""Shared helpers for the job-kit tests. Standard library only.

Paths the tests may read, set by run_tests.py (or by hand, as environment variables):
  JOBKIT_CONFIG   the personal config (default: job-kit.config.md next to the skill folder).
                  "none" turns the personal checks off.
  JOBKIT_ZIP      the packaged skill (default: job-kit.zip next to the skill folder, if any).
  JOBKIT_RESULTS  Triage result folders, separated by os.pathsep (default: every folder under
                  <jobs folder>/Triage that holds a prefilter.json).

Personal values are read at run time only and never printed in full (see mask()).
"""
import contextlib, fnmatch, functools, glob, http.server, importlib.util, io, json, os, re, sys, threading, urllib.parse

TESTS = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(TESTS)
SCRIPTS = os.path.join(SKILL, "scripts")
DATA = os.path.join(SKILL, "data")
FIXTURES = os.path.join(TESTS, "fixtures")

# Files and folders that hold personal data or results. They must be gitignored and must never
# sit in the skill folder or the zip. Each entry is a path relative to the skill folder.
PERSONAL_PATHS = [
    "job-kit.config.md", "companies.json", "company_policies.json", "index.html", "private/notes.md", "Triage/run/prefilter.json", "postings/Acme - 1.md", "postings/postings.jsonl", "postings.jsonl",
    "crawl-state.json", "crawl-state-swe.json", "prefilter.json", "prefilter.md", "verdicts.json",
    "jobs.html", "shortlist.html", "addresses.json", "Resume - Name.pdf", "Resume - Name.md", "Cover Letter - Acme.md",
    "Tailoring Note - Acme.md", "cv.pdf", "Applications/applications.json", "applications.json",
    "applications.json.bak", "applications.html", "Acme/Sent/2026-01-01 - cv.pdf",
]
# Basenames (or folder names) that mark a personal file wherever it shows up.
PERSONAL_NAMES = [
    r"job-kit\.config\.md", r"companies\.json", r"company_policies\.json", r"index\.html", r"crawl-state.*\.json", r"prefilter\.(json|md)", r"verdicts\.json", r"shortlist.*\.html",
    r"addresses\.json", r"postings\.jsonl", r"applications\.(json|html)(\.bak|\.tmp)?", r"Resume - .*", r"Cover Letter.*", r"Tailoring Note.*",
]
PERSONAL_DIRS = {"private", "Triage", "postings", "Applications", "Sent"}
SKIP_DIRS = {".git", "__pycache__", "private", ".pytest_cache"}

_warnings = []
for _k in ("NO_PROXY", "no_proxy"):  # the mock servers run on 127.0.0.1 and must not go through a proxy
    os.environ[_k] = ",".join(x for x in (os.environ.get(_k, ""), "127.0.0.1,localhost") if x)


def warn(msg):
    """A finding worth reading that does not fail the run."""
    _warnings.append(msg)


def warnings():
    return list(_warnings)


def mask(value):
    """Show enough of a personal value to recognise it, not enough to repeat it."""
    v = str(value)
    return (v[:2] + "***" if len(v) > 4 else "***") + f" ({len(v)} chars)"


@functools.lru_cache(maxsize=None)
def _code(path):
    with open(path, "rb") as f:
        return compile(f.read(), path, "exec")


def load(name):
    """Import a skill script as a fresh module, without running its main(). Tests patch the module they
    get, so only the compiled code is shared between calls, never the module."""
    path = os.path.join(SCRIPTS, name + ".py")
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("jobkit_" + name, path))
    exec(_code(path), mod.__dict__)
    return mod


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def write(data, *parts):
    """Write text, or anything else as JSON, to the joined path; make its folder first. Returns the path."""
    path = os.path.join(*parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))
    return path


def run_main(mod, argv):
    """Run a script's main() in-process with argv; return (exit code, stdout, stderr)."""
    out, err, code = io.StringIO(), io.StringIO(), 0
    old = sys.argv
    sys.argv = [mod.__name__] + list(argv)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                r = mod.main()
                code = r if isinstance(r, int) else 0
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
                if isinstance(e.code, str):
                    err.write(e.code)
    finally:
        sys.argv = old
    return code, out.getvalue(), err.getvalue()


def subprocess_env():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for k in ("NO_PROXY", "no_proxy"):  # local mock servers must not go through a proxy
        env[k] = ",".join(x for x in (env.get(k, ""), "127.0.0.1,localhost") if x)
    return env


# ---- skill files

def skill_files(root=SKILL, include_tests=True):
    """Every file of the skill folder, relative paths with '/', without private/ and caches."""
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and (include_tests or os.path.relpath(os.path.join(d, x), root) != "tests")]
        for f in files:
            if f.endswith((".pyc", ".pyo")):
                continue
            out.append(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/"))
    return sorted(out)


def is_personal_path(rel):
    rel_norm = rel.replace("\\", "/")
    if rel_norm.startswith("tests/fixtures/"):
        return False
    parts = rel_norm.split("/")
    if any(p in PERSONAL_DIRS for p in parts[:-1]):
        return True
    return any(re.fullmatch(p, parts[-1]) for p in PERSONAL_NAMES)


# ---- a small .gitignore matcher (the subset the skill uses: globs, leading '/', trailing '/')

def gitignore_patterns(path):
    pats = []
    for line in read(path).splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            pats.append(line)
    return pats


def ignored(rel, patterns):
    parts = rel.split("/")
    result = False
    for pat in patterns:
        neg = pat.startswith("!")
        p = pat[1:] if neg else pat
        dir_only = p.endswith("/")
        p = p.rstrip("/")
        anchored = p.startswith("/") or "/" in p
        p = p.lstrip("/")
        hit = False
        candidates = range(len(parts) - 1) if dir_only else range(len(parts))
        for i in candidates:
            if anchored:
                hit = fnmatch.fnmatchcase("/".join(parts[:i + 1]), p)
            else:
                hit = fnmatch.fnmatchcase(parts[i], p)
            if hit:
                break
        if hit:
            result = not neg
    return result


# ---- personal config, zip and Triage results (all optional)

def config_path():
    v = os.environ.get("JOBKIT_CONFIG", "")
    if v.lower() == "none":
        return None
    if v:
        return v if os.path.isfile(v) else None
    for c in (os.path.join(SKILL, "..", "job-kit.config.md"), os.path.join(SKILL, "private", "job-kit.config.md")):
        if os.path.isfile(c):
            return os.path.abspath(c)
    return None


def personal_config():
    p = config_path()
    if not p:
        return None, {}
    return p, load("triage_prefilter").parse_config(read(p))


def jobs_folder():
    p, cfg = personal_config()
    if not p:
        return None
    jf = cfg.get("jobs_folder") or ""
    return jf if jf and os.path.isdir(jf) else os.path.dirname(p)


def zip_path():
    v = os.environ.get("JOBKIT_ZIP", "")
    if v.lower() == "none":
        return None
    if v:
        return v if os.path.isfile(v) else None
    c = os.path.join(SKILL, "..", "job-kit.zip")
    return os.path.abspath(c) if os.path.isfile(c) else None


def result_dirs():
    v = os.environ.get("JOBKIT_RESULTS", "")
    if v.lower() == "none":
        return []
    if v:
        out = []
        for d in v.split(os.pathsep):
            if os.path.isfile(os.path.join(d, "prefilter.json")):
                out.append(d)
            else:
                out.extend(sorted(os.path.dirname(p) for p in glob.glob(os.path.join(d, "*", "prefilter.json"))))
        return [d for d in out if os.path.basename(d) != "_all"]
    jf = jobs_folder()
    if not jf:
        return []
    return sorted(os.path.dirname(p) for p in glob.glob(os.path.join(jf, "Triage", "**", "prefilter.json"), recursive=True))


# ---- result page checks

NETWORK = [
    (r"<script[^>]*\bsrc\s*=", "external script"),
    (r"<link[^>]*\bhref\s*=\s*[\"']?(https?:)?//", "external stylesheet or link"),
    (r"<(img|iframe|video|audio|source|embed|object)[^>]*\b(src|data)\s*=\s*[\"']?(https?:)?//", "remote media"),
    (r"@import", "CSS @import"),
    (r"url\(\s*[\"']?(https?:)?//", "remote CSS url()"),
    (r"\bfetch\s*\(", "fetch() call"),
    (r"XMLHttpRequest|WebSocket|EventSource|navigator\.sendBeacon", "network API"),
    (r"<base\b", "<base> tag"),
    (r"http-equiv\s*=\s*[\"']?refresh", "meta refresh"),
]


def page_data(html):
    """Split a shortlist page into its code and its embedded DATA JSON."""
    m = re.search(r"const DATA=(.*?);\n", html, re.S)
    if not m:
        return html, None
    return html[:m.start()] + html[m.end():], json.loads(m.group(1))


def network_loads(html):
    """Return what in the page's own code would load something over the network."""
    code, _ = page_data(html)
    return [why for pat, why in NETWORK if re.search(pat, code, re.I)]


# ---- a local HTTP server for script tests

class MockServer:
    """Serve handler(method, path, query, body) -> (status, content_type, text) on 127.0.0.1."""

    def __init__(self, handler):
        outer = self
        self.handler, self.requests = handler, []

        class H(http.server.BaseHTTPRequestHandler):
            def _go(self, method):
                u = urllib.parse.urlparse(self.path)
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n).decode("utf-8") if n else ""
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                outer.requests.append((method, u.path, q, self.headers.get("User-Agent", "")))
                status, ctype, text = outer.handler(method, u.path, q, body)
                data = text if isinstance(text, bytes) else text.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._go("GET")

            def do_POST(self):
                self._go("POST")

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def __enter__(self):
        # shutdown() waits for the next poll, 0.5 s by default
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()
