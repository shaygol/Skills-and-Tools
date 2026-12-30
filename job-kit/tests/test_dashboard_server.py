"""Tests for serve_dashboard.py, Dismiss/Restore persistence, and Job Dashboard UI."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import helpers as h  # noqa: E402
import serve_dashboard as sd  # noqa: E402
import triage_prefilter as tp  # noqa: E402


class TestDashboardServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        """Build the jobs folder and its pages once; every test works on its own copy."""
        tmp = tempfile.TemporaryDirectory(prefix="jobkit-dash-test-")
        cls.addClassCleanup(tmp.cleanup)
        cls.built = Path(tmp.name) / "jobs"
        (cls.built / "Triage" / "Search - 2026-01-01" / "postings").mkdir(parents=True)
        # Minimal prefilter + verdicts so build_results_page and build_index work
        pf = {
            "read": 1,
            "reposts_merged": 0,
            "rows": [{
                "id": "job-101",
                "title": "Senior Systems Engineer",
                "company": "Acme Corp",
                "location": "Tel Aviv",
                "mode": "Hybrid, 2 days",
                "posted": "2026-01-01",
                "link": "https://example.com/jobs/101",
                "source": "greenhouse",
                "years": "5+",
                "level": "ok",
                "location_check": "ok",
                "commute": "train",
                "required": 2,
                "matched": 2,
                "requirements": ["C++", "Linux"],
                "nice_to_have": [],
                "stack": ["C++", "Linux"],
                "gaps": [],
                "status": "review",
                "reasons": [],
                "hints": [],
                "file": "",
            }],
        }
        ver = {
            "job-101": {
                "verdict": "High",
                "reason": "Strong systems match.",
            }
        }
        run_dir = cls.built / "Triage" / "Search - 2026-01-01"
        (run_dir / "prefilter.json").write_text(json.dumps(pf), encoding="utf-8")
        (run_dir / "verdicts.json").write_text(json.dumps(ver), encoding="utf-8")
        (run_dir / "postings" / "postings.jsonl").write_text(
            json.dumps({"id": "job-101", "title": "Senior Systems Engineer", "company": "Acme Corp",
                        "location": "Tel Aviv", "mode": "Hybrid, 2 days", "posted": "2026-01-01",
                        "link": "https://example.com/jobs/101", "source": "greenhouse", "body": "C++ Linux systems"}) + "\n",
            encoding="utf-8",
        )
        for script, args in [("build_results_page", ["--prefilter", str(run_dir / "prefilter.json"), "--verdicts", str(run_dir / "verdicts.json"),
                                                     "--out", str(run_dir / "jobs.html"), "--title", "Search - 2026-01-01"]),
                             ("build_index", [])]:
            code, _, err = h.run_main(h.load(script), ["--jobs-folder", str(cls.built), *args])
            assert code == 0, err

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="jobkit-dash-test-")
        self.root = Path(self._tmp.name) / "jobs"
        shutil.copytree(self.built, self.root)
        self.srv = sd.DashboardServer(self.root, port=0, idle_close=60.0, startup_grace=300.0)
        self.thread = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.srv.port}"

    def tearDown(self) -> None:
        self.srv.stop_event.set()
        if self.srv._rebuild_timer is not None:  # a save schedules a rebuild; do not let it outlive the test
            self.srv._rebuild_timer.cancel()
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=2.0)
        self._tmp.cleanup()

    def _req(self, path: str, method: str = "GET", body: dict | None = None, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        hdrs = {"Content-Type": "application/json"} if data is not None else {}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(self.base + path, data=data, headers=hdrs, method=method)
        return urllib.request.urlopen(req, timeout=5.0)

    def test_binds_loopback_only_and_pings(self) -> None:
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")
        with self._req("/api/ping") as r:
            self.assertEqual(r.status, 200)
            payload = json.loads(r.read().decode("utf-8"))
            self.assertEqual(payload, {"ok": True, "mode": "live"})

    def test_html_injects_token_and_uses_job_dashboard_title(self) -> None:
        with self._req("/index.html") as r:
            html = r.read().decode("utf-8")
        self.assertIn("<title>Job Dashboard</title>", html)
        self.assertIn(f'<meta name="job-kit-token" content="{self.srv.token}">', html)
        # jobs.html has no explicit </head>; bridge injection must still keep <!doctype html> first (no Quirks Mode).
        with self._req("/Triage/Search%20-%202026-01-01/jobs.html") as r:
            jobs_html = r.read().decode("utf-8")
        self.assertTrue(jobs_html.lstrip().lower().startswith("<!doctype html>"), "<!doctype html> must stay first")
        self.assertIn(f'<meta name="job-kit-token" content="{self.srv.token}">', jobs_html)
        # Disk copy must NOT contain the session token
        disk_html = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertNotIn(self.srv.token, disk_html)

    def test_live_badge_is_hidden_on_file_and_sized_when_live(self) -> None:
        html = (self.root / "index.html").read_text(encoding="utf-8")
        # Opened as a file the badge keeps the hidden attribute, and no style may override it.
        self.assertTrue("[hidden]{display:none!important}" in html,
                        "no [hidden] rule: class display styles override the hidden attribute")
        badge_lines = [line for line in html.splitlines() if 'id="liveBadge"' in line]
        self.assertEqual(len(badge_lines), 1)
        self.assertIn("hidden", badge_lines[0])
        self.assertNotIn("display:", badge_lines[0])
        # Connected to the live server the badge is shown, so it needs a size and a colour.
        rule = re.search(r"#liveBadge\{([^}]*)\}", html)
        self.assertIsNotNone(rule, "#liveBadge has no CSS rule, so it renders 0x0 when shown")
        self.assertRegex(rule.group(1), r"width:\s*\d")
        self.assertRegex(rule.group(1), r"height:\s*\d")
        self.assertIn("background:", rule.group(1))

    def test_security_rejects_missing_token_bad_origin_and_dotfiles(self) -> None:
        # Missing token -> 403
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req("/api/dismiss", method="POST", body={"id": "job-101"})
        self.assertEqual(ctx.exception.code, 403)

        # Bad Origin even with valid token -> 403
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req(
                "/api/dismiss", method="POST", body={"id": "job-101"},
                headers={"X-JobKit-Token": self.srv.token, "Origin": "https://evil.example"},
            )
        self.assertEqual(ctx.exception.code, 403)

        # Dotfile blocked -> 403
        (self.root / ".dashboard-server.json").write_text('{"port": 1}', encoding="utf-8")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req("/.dashboard-server.json")
        self.assertEqual(ctx.exception.code, 403)

    def test_rejected_post_body_does_not_break_the_connection(self) -> None:
        # A refused POST must still consume its body: left unread, it becomes the next "request" on
        # the keep-alive connection, and on Windows the server's close resets the client (WinError 10053).
        import http.client
        body = json.dumps({"id": "job-101", "pad": "x" * 2000})
        cases = [("/api/dismiss", {}),                                          # no token
                 ("/api/dismiss", {"X-JobKit-Token": self.srv.token, "Origin": "https://evil.example"}),
                 ("/api/nowhere", {"X-JobKit-Token": self.srv.token})]           # unknown endpoint
        for path, extra in cases:
            with self.subTest(path=path, headers=sorted(extra)):
                conn = http.client.HTTPConnection("127.0.0.1", self.srv.port, timeout=5.0)
                try:
                    conn.request("POST", path, body=body, headers={"Content-Type": "application/json", **extra})
                    first = conn.getresponse()
                    first.read()
                    self.assertIn(first.status, (403, 404))
                    conn.request("GET", "/api/ping")
                    second = conn.getresponse()
                    self.assertEqual((second.status, json.loads(second.read())), (200, {"ok": True, "mode": "live"}))
                finally:
                    conn.close()

    def test_dismiss_restore_and_prefilter_integration(self) -> None:
        hdrs = {"X-JobKit-Token": self.srv.token}
        # Dismiss job-101
        with self._req("/api/dismiss", method="POST",
                       body={"id": "job-101", "title": "Senior Systems Engineer", "company": "Acme Corp"},
                       headers=hdrs) as r:
            self.assertEqual(r.status, 200)
            self.assertTrue(json.loads(r.read().decode("utf-8"))["dismissed"])

        dp = self.root / "Triage" / "dismissed.json"
        self.assertTrue(dp.is_file())
        data = json.loads(dp.read_text(encoding="utf-8"))
        self.assertIn("job-101", data)

        # prior_verdicts() in triage_prefilter.py must override an earlier High with Low
        prior = tp.prior_verdicts(str(self.root), str(self.root / "Triage" / "Search - 2026-01-02"))
        self.assertEqual(prior["job-101"]["verdict"], "Low")
        self.assertEqual(prior["job-101"]["run"], "dismissed")

        # The rebuild that follows a save marks the row as Dismissed and keeps the original match
        run_dir = self.root / "Triage" / "Search - 2026-01-01"
        self.assertIsNotNone(self.srv._rebuild_timer, "a save schedules a rebuild")
        self.srv._run_rebuild()
        sl_html = (run_dir / "jobs.html").read_text(encoding="utf-8")
        self.assertIn('"v": "Dismissed"', sl_html)
        self.assertIn('"orig_v": "High"', sl_html)

        # Restore job-101
        with self._req("/api/dismiss", method="POST", body={"id": "job-101", "restore": True}, headers=hdrs) as r:
            self.assertEqual(r.status, 200)
            self.assertFalse(json.loads(r.read().decode("utf-8"))["dismissed"])
        self.assertNotIn("job-101", json.loads(dp.read_text(encoding="utf-8")))

    def test_track_add_and_update_over_api(self) -> None:
        hdrs = {"X-JobKit-Token": self.srv.token}
        with self._req(
            "/api/track", method="POST",
            body={"id": "job-101", "title": "Senior Systems Engineer", "company": "Acme Corp",
                  "link": "https://example.com/jobs/101", "status": "applied"},
            headers=hdrs,
        ) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(json.loads(r.read().decode("utf-8"))["status"], "applied")

        self.assertIsNotNone(self.srv._rebuild_timer, "a save schedules a rebuild")
        apps_file = self.root / "Applications" / "applications.json"
        self.assertTrue(apps_file.is_file())
        apps = json.loads(apps_file.read_text(encoding="utf-8"))
        items = apps.get("applications", apps) if isinstance(apps, dict) else apps
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "applied")

        # Update existing tracked job by job_id
        with self._req(
            "/api/track", method="POST",
            body={"id": "job-101", "title": "Senior Systems Engineer", "company": "Acme Corp", "status": "screening"},
            headers=hdrs,
        ) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(json.loads(r.read().decode("utf-8"))["status"], "screening")

        apps2 = json.loads(apps_file.read_text(encoding="utf-8"))
        items2 = apps2.get("applications", apps2) if isinstance(apps2, dict) else apps2
        self.assertEqual(len(items2), 1)
        self.assertEqual(items2[0]["status"], "screening")

    def test_idle_shutdown_after_last_client_disconnects(self) -> None:
        self.assertFalse(self.srv.should_shutdown())
        self.srv.client_connected()
        self.assertFalse(self.srv.should_shutdown())
        self.srv.client_disconnected()
        self.assertFalse(self.srv.should_shutdown())
        self.srv.last_activity -= self.srv.idle_close  # the idle time has passed
        self.assertTrue(self.srv.should_shutdown())


if __name__ == "__main__":
    unittest.main()
