#!/usr/bin/env python3
"""Local-only HTTP server for the job-kit Job Dashboard.

Binds strictly to 127.0.0.1 on an ephemeral local port (never exposed to the network).
When the dashboard is opened through this server, action buttons (Dismiss/Restore,
Mark Applied/Screening/Interview/Rejected) save directly to disk and rebuild the
shortlist and index in the background. When the last browser tab closes, the server
shuts itself down automatically after a short grace period (~15s so F5 refreshes work).

Usage:
    python serve_dashboard.py --jobs-folder DIR [--port 0] [--idle-close 15] [--no-open]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hmac
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import refuse_inside_skill

STATE_FILENAME = ".dashboard-server.json"
VALID_TRACK_STATUSES = {
    "outreach", "ready", "applied", "screening", "interview",
    "offer", "accepted", "rejected", "withdrawn", "no-response",
}


def dismissed_path(jobs_folder: Path) -> Path:
    return jobs_folder / "Triage" / "dismissed.json"


def load_dismissed(jobs_folder: Path) -> dict[str, dict]:
    p = dismissed_path(jobs_folder)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_dismissed(jobs_folder: Path, data: dict[str, dict]) -> None:
    p = dismissed_path(jobs_folder)
    refuse_inside_skill(str(p))
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def _ping_existing(port: int) -> bool:
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/ping", method="GET")
        with urllib.request.urlopen(req, timeout=1.0) as r:
            if r.status == 200:
                body = json.loads(r.read().decode("utf-8", "ignore"))
                return bool(body.get("ok"))
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return False


def open_in_browser(url: str) -> None:
    """Open URL in the user's browser (prefer Chrome/Edge on Windows so .html editor associations don't hijack)."""
    if sys.platform == "win32":
        for exe in ("chrome.exe", "msedge.exe"):
            found = shutil.which(exe)
            if not found:
                for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""), os.environ.get("LocalAppData", "")):
                    if not base:
                        continue
                    for rel in (
                        Path("Google/Chrome/Application") / exe,
                        Path("Microsoft/Edge/Application") / exe,
                    ):
                        cand = Path(base) / rel
                        if cand.is_file():
                            found = str(cand)
                            break
                    if found:
                        break
            if found:
                try:
                    subprocess.Popen([found, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except OSError:
                    pass
    webbrowser.open(url)


class DashboardServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, jobs_folder: Path, port: int = 0, idle_close: float = 15.0, startup_grace: float = 60.0):
        self.jobs_folder = jobs_folder.resolve()
        self.token = secrets.token_urlsafe(32)
        self.idle_close = max(1.0, float(idle_close))
        self.startup_grace = max(self.idle_close, float(startup_grace))
        self.write_lock = threading.Lock()
        self.client_lock = threading.Lock()
        self.active_clients = 0
        self.had_client = False
        self.last_activity = time.monotonic()
        self.stop_event = threading.Event()
        self._rebuild_timer: threading.Timer | None = None
        self._rebuild_lock = threading.Lock()
        # Bind strictly to 127.0.0.1 loopback only — never exposed to LAN.
        super().__init__(("127.0.0.1", port), DashboardHandler)
        self.port = self.server_address[1]

    def handle_error(self, request, client_address) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)

    def touch(self) -> None:
        with self.client_lock:
            self.last_activity = time.monotonic()

    def client_connected(self) -> None:
        with self.client_lock:
            self.active_clients += 1
            self.had_client = True
            self.last_activity = time.monotonic()

    def client_disconnected(self) -> None:
        with self.client_lock:
            self.active_clients = max(0, self.active_clients - 1)
            self.last_activity = time.monotonic()

    def should_shutdown(self) -> bool:
        with self.client_lock:
            if self.active_clients > 0:
                return False
            elapsed = time.monotonic() - self.last_activity
            limit = self.idle_close if self.had_client else self.startup_grace
            return elapsed >= limit

    def schedule_rebuild(self, delay: float = 0.6) -> None:
        with self._rebuild_lock:
            if self._rebuild_timer is not None:
                self._rebuild_timer.cancel()
            t = threading.Timer(delay, self._run_rebuild)
            t.daemon = True
            self._rebuild_timer = t
            t.start()

    def _run_rebuild(self) -> None:
        with self.write_lock:
            try:
                self._rebuild_html_locked()
            except Exception as e:
                print(f"[dashboard-server] rebuild error: {e}", file=sys.stderr)

    def _rebuild_html_locked(self) -> None:
        scripts_dir = Path(__file__).resolve().parent
        triage_dir = self.jobs_folder / "Triage"
        apps_file = self.jobs_folder / "Applications" / "applications.json"
        if triage_dir.is_dir():
            for sub in sorted(triage_dir.iterdir()):
                if not sub.is_dir() or sub.name.startswith("_"):
                    continue
                pf = sub / "prefilter.json"
                if not pf.is_file():
                    continue
                cmd = [
                    sys.executable, str(scripts_dir / "build_results_page.py"),
                    "--prefilter", str(pf),
                    "--verdicts", str(sub / "verdicts.json"),
                    "--jobs-folder", str(self.jobs_folder),
                    "--out", str(sub / "jobs.html"),
                    "--title", sub.name,
                ]
                if apps_file.is_file():
                    cmd.extend(["--applications", str(apps_file)])
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        subprocess.run(
            [sys.executable, str(scripts_dir / "build_index.py"), "--jobs-folder", str(self.jobs_folder)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )

    def apply_dismiss(self, job_id: str, title: str = "", company: str = "", restore: bool = False) -> bool:
        job_id = str(job_id or "").strip()
        if not job_id or len(job_id) > 200:
            raise ValueError("invalid job_id")
        with self.write_lock:
            data = load_dismissed(self.jobs_folder)
            if restore:
                data.pop(job_id, None)
            else:
                data[job_id] = {
                    "date": dt.date.today().isoformat(),
                    "title": str(title or "")[:200],
                    "company": str(company or "")[:120],
                    "reason": "Dismissed by user",
                }
            save_dismissed(self.jobs_folder, data)
        self.schedule_rebuild()
        return not restore

    def apply_track(self, payload: dict) -> dict:
        job_id = str(payload.get("id") or "").strip()
        status = str(payload.get("status") or "").strip().lower()
        title = str(payload.get("title") or "").strip()
        company = str(payload.get("company") or "").strip()
        link = str(payload.get("link") or "").strip()
        if not job_id or len(job_id) > 200:
            raise ValueError("invalid job_id")
        if status not in VALID_TRACK_STATUSES:
            raise ValueError(f"unsupported status: {status}")

        scripts_dir = Path(__file__).resolve().parent
        track_py = str(scripts_dir / "track.py")
        apps_file = self.jobs_folder / "Applications" / "applications.json"

        with self.write_lock:
            existing_id = None
            if apps_file.is_file():
                try:
                    raw = json.loads(apps_file.read_text(encoding="utf-8"))
                    items = raw.get("applications", raw) if isinstance(raw, dict) else raw
                    for a in items:
                        if isinstance(a, dict) and str(a.get("job_id") or "") == job_id:
                            existing_id = a.get("id")
                            break
                except (OSError, ValueError):
                    pass

            if existing_id:
                cmd = [
                    sys.executable, track_py,
                    "--jobs-folder", str(self.jobs_folder),
                    "update", str(existing_id),
                    "--status", status,
                    "--note", f"Updated to {status} from Job Dashboard",
                ]
            else:
                if not company or not title:
                    raise ValueError("company and title required for new application")
                cmd = [
                    sys.executable, track_py,
                    "--jobs-folder", str(self.jobs_folder),
                    "add",
                    "--company", company,
                    "--role", title,
                    "--job-id", job_id,
                    "--status", status,
                    "--note", f"Marked {status} from Job Dashboard",
                ]
                if link.startswith("https://") or link.startswith("http://"):
                    cmd.extend(["--link", link])

            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "track.py failed")

        # track.py already rebuilds applications.html, _all/jobs.html, and index.html;
        # schedule a quick refresh of per-run shortlists too.
        self.schedule_rebuild(delay=0.3)
        return {"ok": True, "status": status, "id": job_id}


class DashboardHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # quiet by default
        return

    def _valid_host(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        p = self.server.port
        return host in (f"127.0.0.1:{p}", f"localhost:{p}")

    def _valid_origin(self) -> bool:
        origin = (self.headers.get("Origin") or "").strip().lower()
        if not origin:
            return True
        p = self.server.port
        return origin in (f"http://127.0.0.1:{p}", f"http://localhost:{p}")

    def _valid_token(self, query_token: str = "") -> bool:
        tok = (self.headers.get("X-JobKit-Token") or query_token or "").strip()
        return bool(tok) and hmac.compare_digest(tok, self.server.token)

    def _send_json(self, code: int, obj: dict) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _discard_body(self) -> None:
        """Read and drop a request body the reply does not use. Left unread, it is parsed as the next
        request on this keep-alive connection, and closing a socket with unread data makes Windows
        reset it, so the client can lose the reply (WinError 10053)."""
        try:
            n = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            n = -1
        if 0 < n <= 65536:
            self.rfile.read(n)
        elif n != 0:
            self.close_connection = True

    def _read_json(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            raise ValueError("invalid content-length")
        if n < 0 or n > 65536:
            self.close_connection = True  # the body stays unread, so this connection cannot carry another request
            raise ValueError("payload too large")
        raw = self.rfile.read(n) if n else b"{}"
        obj = json.loads(raw.decode("utf-8"))
        if not isinstance(obj, dict):
            raise ValueError("expected JSON object")
        return obj

    def do_GET(self) -> None:
        if not self._valid_host():
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden host"})
            return
        self.server.touch()
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        if path == "/api/ping":
            self._send_json(HTTPStatus.OK, {"ok": True, "mode": "live"})
            return

        if path == "/api/events":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            self.server.client_connected()
            try:
                self.wfile.write(b"event: ready\ndata: {\"ok\":true}\n\n")
                self.wfile.flush()
                while not self.server.stop_event.is_set():
                    self.server.stop_event.wait(timeout=10.0)
                    if self.server.stop_event.is_set():
                        break
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    self.server.touch()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                self.server.client_disconnected()
            return

        # Serve static files strictly inside jobs_folder
        rel = urllib.parse.unquote(path.lstrip("/")) or "index.html"
        target = (self.server.jobs_folder / rel).resolve()
        try:
            rel_parts = target.relative_to(self.server.jobs_folder).parts
        except ValueError:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden path"})
            return
        if any(part.startswith(".") for part in rel_parts):
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden file"})
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})
            return

        ctype, _ = mimetypes.guess_type(str(target))
        ctype = ctype or "application/octet-stream"
        data = target.read_bytes()
        if target.suffix.lower() in (".html", ".htm"):
            text = data.decode("utf-8", errors="replace")
            tok_js = json.dumps(self.server.token)
            bridge = (
                f'<meta name="job-kit-token" content="{self.server.token}">\n'
                "<script>(function(){"
                f"var T={tok_js};"
                "window.__JOBKIT_LIVE__={"
                "token:T,"
                "post:function(p,b){return fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-JobKit-Token':T},body:JSON.stringify(b)}).then(function(r){return r.json().then(function(j){if(!r.ok||!j.ok)throw new Error(j.error||'save failed');return j})})},"
                "connect:function(onReady,onErr){var es=new EventSource('/api/events');if(onReady)es.addEventListener('ready',onReady);if(onErr)es.onerror=onErr;window.addEventListener('pagehide',function(){try{es.close()}catch(e){}});return es}"
                "};"
                "})();</script>"
            )
            if "</head>" in text:
                text = text.replace("</head>", bridge + "\n</head>", 1)
            elif "<script>" in text:
                text = text.replace("<script>", bridge + "\n<script>", 1)
            else:
                m = re.match(r"(?is)^\s*<!doctype[^>]*>\s*", text)
                text = (text[:m.end()] + bridge + "\n" + text[m.end():]) if m else (bridge + text)
            data = text.encode("utf-8")
            ctype = "text/html; charset=utf-8"

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        if not self._valid_host() or not self._valid_origin():
            self._discard_body()
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden origin/host"})
            return
        parsed = urllib.parse.urlsplit(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        qtok = (qs.get("token") or [""])[0]
        if not self._valid_token(qtok):
            self._discard_body()
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "invalid token"})
            return
        self.server.touch()
        path = parsed.path

        if path == "/api/dismiss":
            try:
                body = self._read_json()
                dismissed = self.server.apply_dismiss(
                    body.get("id", ""),
                    title=body.get("title", ""),
                    company=body.get("company", ""),
                    restore=bool(body.get("restore", False)),
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "dismissed": dismissed})
            except (ValueError, OSError) as e:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(e)})
            return

        if path == "/api/track":
            try:
                body = self._read_json()
                res = self.server.apply_track(body)
                self._send_json(HTTPStatus.OK, res)
            except (ValueError, RuntimeError, OSError) as e:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(e)})
            return

        if path == "/api/shutdown":
            self._discard_body()
            self._send_json(HTTPStatus.OK, {"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            self.server.stop_event.set()
            return

        self._discard_body()
        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "unknown endpoint"})


def main() -> int:
    ap = argparse.ArgumentParser(description="Local-only 127.0.0.1 server for the job-kit Job Dashboard.")
    ap.add_argument("--jobs-folder", required=True, help="Path to the user's jobs folder (containing index.html)")
    ap.add_argument("--port", type=int, default=0, help="Local port on 127.0.0.1 (0 = ephemeral free port)")
    ap.add_argument("--idle-close", type=float, default=15.0, help="Seconds after last tab closes before exiting")
    ap.add_argument("--startup-grace", type=float, default=60.0, help="Seconds to wait for first browser connection")
    ap.add_argument("--no-open", action="store_true", help="Do not launch a browser window")
    a = ap.parse_args()

    jobs_folder = Path(a.jobs_folder).resolve()
    refuse_inside_skill(str(jobs_folder))
    if not jobs_folder.is_dir():
        sys.exit(f"jobs folder not found: {jobs_folder}")

    state_file = jobs_folder / STATE_FILENAME
    if state_file.is_file():
        try:
            st = json.loads(state_file.read_text(encoding="utf-8"))
            existing_port = int(st.get("port") or 0)
            if existing_port and _ping_existing(existing_port):
                url = f"http://127.0.0.1:{existing_port}/"
                print(f"Job Dashboard already running at {url}", flush=True)
                if not a.no_open:
                    open_in_browser(url)
                return 0
        except (OSError, ValueError):
            pass

    srv = DashboardServer(jobs_folder, port=a.port, idle_close=a.idle_close, startup_grace=a.startup_grace)
    url = f"http://127.0.0.1:{srv.port}/"
    state_file.write_text(json.dumps({"pid": os.getpid(), "port": srv.port, "url": url}, indent=2) + "\n", encoding="utf-8")
    print(f"Job Dashboard serving {jobs_folder} at {url} (local-only 127.0.0.1; auto-closes {a.idle_close:.0f}s after browser closes)", flush=True)

    def watchdog() -> None:
        while not srv.stop_event.wait(timeout=1.0):
            if srv.should_shutdown():
                srv.stop_event.set()
                srv.shutdown()
                break

    threading.Thread(target=watchdog, daemon=True).start()
    if not a.no_open:
        open_in_browser(url)

    try:
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        srv.stop_event.set()
        srv.server_close()
        try:
            if state_file.is_file():
                cur = json.loads(state_file.read_text(encoding="utf-8"))
                if cur.get("pid") == os.getpid():
                    state_file.unlink(missing_ok=True)
        except (OSError, ValueError):
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
