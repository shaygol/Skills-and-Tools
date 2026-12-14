#!/usr/bin/env python3
"""Check for and apply job-kit skill updates. Standard library only.

Handles both install modes:
  - Git clone (symlinked/linked into agent skills): fetches origin and fast-forwards
    on the default branch when the working tree is clean.
  - Standalone folder (installed from URL / copied without .git): checks GitHub
    commits for job-kit/, downloads the branch tarball on --apply, extracts only
    job-kit/ (preserving any local private/ folder), and writes VERSION.

Usage:
    python update_skill.py --check
    python update_skill.py --apply
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import skill_version

DEFAULT_REPO = "shaygol/Skills-and-Tools"
DEFAULT_BRANCH = "main"
SKILL_SUBDIR = "job-kit"
USER_AGENT = "job-kit-updater/1.0"
SKIP_TOP = {"tests", "__pycache__", ".pytest_cache"}


def format_version(iso_date: str, sha: str) -> str:
    """Turn an ISO-8601 date (YYYY-MM-DD...) and commit SHA into YY-MM-DD-<4hex>."""
    m = re.match(r"^\d{2}(\d{2}-\d{2}-\d{2})", (iso_date or "").strip())
    short = (sha or "").strip()[:4].lower()
    if m and len(short) == 4:
        return f"{m.group(1)}-{short}"
    return short


def _git(cwd: str, *args: str, timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", cwd, *args],
        capture_output=True, text=True, timeout=timeout,
    )


def detect_git_root(skill_dir: str) -> str | None:
    """Return the git repository top-level if skill_dir lives inside a git clone."""
    real = os.path.realpath(skill_dir)
    try:
        r = _git(real, "rev-parse", "--show-toplevel")
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    top = r.stdout.strip()
    return os.path.realpath(top) if top else None


def _http_get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_remote_commits(repo: str, branch: str, api_base: str = "https://api.github.com", limit: int = 10) -> list[dict]:
    """Return recent commits touching job-kit/ from the GitHub Commits API."""
    q = urllib.parse.urlencode({"sha": branch, "path": SKILL_SUBDIR, "per_page": str(limit)})
    url = f"{api_base.rstrip('/')}/repos/{repo}/commits?{q}"
    raw = _http_get(url)
    data = json.loads(raw.decode("utf-8", errors="replace"))
    if not isinstance(data, list):
        raise ValueError("unexpected GitHub API response")
    out = []
    for item in data:
        sha = (item.get("sha") or "").strip()
        commit = item.get("commit") or {}
        author = commit.get("committer") or commit.get("author") or {}
        date = author.get("date") or ""
        msg = (commit.get("message") or "").splitlines()[0].strip()
        if sha:
            out.append({
                "sha": sha,
                "version": format_version(date, sha),
                "date": date[:10],
                "message": msg,
            })
    return out


def _current_hash_prefix(ver: str) -> str:
    m = re.search(r"([0-9a-fA-F]{4,40})$", (ver or "").strip())
    return m.group(1).lower() if m else ""


def _commits_since(commits: list[dict], current_ver: str) -> list[dict]:
    cur_hash = _current_hash_prefix(current_ver)
    if not cur_hash:
        return commits
    newer = []
    for c in commits:
        if c["sha"].lower().startswith(cur_hash) or c["version"] == current_ver:
            break
        newer.append(c)
    return newer


def check_git(skill_dir: str, git_root: str, branch: str) -> int:
    cur = skill_version(skill_dir)
    print(f"mode: git ({git_root})")
    print(f"current: {cur or 'unknown'}")
    br = _git(git_root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    dirty = bool(_git(git_root, "status", "--porcelain").stdout.strip())
    if br != branch:
        print(f"note: currently on branch '{br}' (default: '{branch}')")
    if dirty:
        print("note: working tree has uncommitted changes")
    r = _git(git_root, "fetch", "origin", branch, timeout=30)
    if r.returncode != 0:
        print(f"fetch failed: {r.stderr.strip() or r.stdout.strip()}", file=sys.stderr)
        return 1
    rel_skill = os.path.relpath(os.path.realpath(skill_dir), git_root).replace("\\", "/")
    log = _git(git_root, "log", "--oneline", f"HEAD..origin/{branch}", "--", rel_skill).stdout.strip()
    remote_raw = _git(git_root, "log", "-1", "--date=format:%y-%m-%d", "--format=%cd-%H", f"origin/{branch}", "--", rel_skill).stdout.strip()
    latest = ""
    if "-" in remote_raw:
        dp, sha = remote_raw.rsplit("-", 1)
        latest = f"{dp}-{sha[:4].lower()}"
    print(f"latest: {latest or cur or 'unknown'}")
    if not log:
        print("status: up to date")
        return 0
    lines = log.splitlines()
    print(f"status: {len(lines)} new commit(s) available")
    for ln in lines[:10]:
        print(f"  {ln}")
    return 0


def apply_git(skill_dir: str, git_root: str, branch: str) -> int:
    before = skill_version(skill_dir)
    br = _git(git_root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if br != branch:
        print(f"refusing to pull: repository is on branch '{br}', not '{branch}'", file=sys.stderr)
        return 1
    if _git(git_root, "status", "--porcelain").stdout.strip():
        print("refusing to pull: working tree has uncommitted changes", file=sys.stderr)
        return 1
    r = _git(git_root, "pull", "--ff-only", "origin", branch, timeout=30)
    if r.returncode != 0:
        print(f"git pull failed: {r.stderr.strip() or r.stdout.strip()}", file=sys.stderr)
        return 1
    after = skill_version(skill_dir)
    print(f"updated: {before or 'unknown'} -> {after or 'unknown'}")
    return 0


def check_standalone(skill_dir: str, repo: str, branch: str, api_base: str) -> int:
    cur = skill_version(skill_dir)
    print(f"mode: standalone ({skill_dir})")
    print(f"current: {cur or 'unknown'}")
    try:
        commits = fetch_remote_commits(repo, branch, api_base=api_base)
    except (OSError, urllib.error.URLError, ValueError) as e:
        print(f"update check failed: {e}", file=sys.stderr)
        return 1
    if not commits:
        print("latest: unknown (no commits returned)")
        return 1
    latest = commits[0]["version"]
    print(f"latest: {latest}")
    newer = _commits_since(commits, cur)
    if not newer:
        print("status: up to date")
        return 0
    print(f"status: {len(newer)} new commit(s) available")
    for c in newer[:10]:
        print(f"  {c['version']} {c['message']}")
    return 0


def _extract_skill_tarball(tar_bytes: bytes, dest_dir: str) -> int:
    """Safely extract only <top>/job-kit/* members into dest_dir. Returns file count."""
    count = 0
    dest_real = os.path.realpath(dest_dir)
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tf:
        for m in tf.getmembers():
            if m.issym() or m.islnk() or not (m.isfile() or m.isdir()):
                continue
            parts = [p for p in m.name.replace("\\", "/").split("/") if p and p != "."]
            if ".." in parts or len(parts) < 3 or parts[1] != SKILL_SUBDIR:
                continue
            rel_parts = parts[2:]
            if rel_parts[0] in SKIP_TOP:
                continue
            target = os.path.realpath(os.path.join(dest_real, *rel_parts))
            if not (target == dest_real or target.startswith(dest_real + os.sep)):
                continue
            if m.isdir():
                os.makedirs(target, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                src = tf.extractfile(m)
                if src is not None:
                    with open(target, "wb") as out:
                        shutil.copyfileobj(src, out)
                    count += 1
    return count


def _sync_dir(src_dir: str, dst_dir: str) -> None:
    """Replace files in dst_dir from src_dir while preserving dst_dir/private/."""
    for name in os.listdir(dst_dir):
        if name == "private":
            continue
        p = os.path.join(dst_dir, name)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p)
        else:
            os.remove(p)
    for name in os.listdir(src_dir):
        if name == "private":
            continue
        s = os.path.join(src_dir, name)
        d = os.path.join(dst_dir, name)
        if os.path.isdir(s):
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)


def apply_standalone(skill_dir: str, repo: str, branch: str, api_base: str, tarball_url: str | None) -> int:
    before = skill_version(skill_dir)
    if not os.access(skill_dir, os.W_OK):
        print(f"skill folder is read-only ({skill_dir}); re-download from https://github.com/{repo}", file=sys.stderr)
        return 1
    try:
        commits = fetch_remote_commits(repo, branch, api_base=api_base, limit=1)
    except (OSError, urllib.error.URLError, ValueError) as e:
        print(f"failed to fetch commit metadata: {e}", file=sys.stderr)
        return 1
    if not commits:
        print("no commits found on remote", file=sys.stderr)
        return 1
    latest = commits[0]["version"]
    url = tarball_url or f"https://github.com/{repo}/archive/refs/heads/{branch}.tar.gz"
    try:
        tar_bytes = _http_get(url, timeout=60)
    except (OSError, urllib.error.URLError) as e:
        print(f"failed to download update archive: {e}", file=sys.stderr)
        return 1
    tmp = tempfile.mkdtemp(prefix="jobkit-update-")
    try:
        count = _extract_skill_tarball(tar_bytes, tmp)
        if count == 0 or not os.path.isfile(os.path.join(tmp, "SKILL.md")):
            print("update archive did not contain a valid job-kit/SKILL.md", file=sys.stderr)
            return 1
        with open(os.path.join(tmp, "VERSION"), "w", encoding="utf-8") as f:
            f.write(f"{latest}\n")
        _sync_dir(tmp, skill_dir)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"updated: {before or 'unknown'} -> {latest} ({count} files)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check for or apply job-kit skill updates.")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="check for available updates without modifying files (default)")
    mode.add_argument("--apply", action="store_true", help="apply the latest update")
    ap.add_argument("--skill-dir", default=os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")),
                    help="path to the job-kit skill folder")
    ap.add_argument("--repo", default=DEFAULT_REPO, help=f"GitHub owner/repo (default: {DEFAULT_REPO})")
    ap.add_argument("--branch", default=DEFAULT_BRANCH, help=f"branch name (default: {DEFAULT_BRANCH})")
    ap.add_argument("--api-base", default="https://api.github.com", help="GitHub API base URL (for testing)")
    ap.add_argument("--tarball-url", default=None, help="override tarball URL (for testing)")
    a = ap.parse_args(argv)

    skill_dir = os.path.realpath(a.skill_dir)
    git_root = detect_git_root(skill_dir)
    if a.apply:
        if git_root:
            return apply_git(skill_dir, git_root, a.branch)
        return apply_standalone(skill_dir, a.repo, a.branch, a.api_base, a.tarball_url)
    if git_root:
        return check_git(skill_dir, git_root, a.branch)
    return check_standalone(skill_dir, a.repo, a.branch, a.api_base)


if __name__ == "__main__":
    sys.exit(main())
