"""Builds an upload zip for one skill (or all), for agents that cannot link to this repository,
such as skills uploaded to a Claude account.

  python tools/package_skill.py job-kit        # -> dist/job-kit.zip
  python tools/package_skill.py --all          # every skill folder

The zip holds the files git would publish from that skill folder (so ignored and private files never
go in), without tests, plus a VERSION file with the commit it was built from. After uploading, the
VERSION file tells which repository commit the uploaded copy matches.
"""
import argparse, os, subprocess, sys, zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_PARTS = {"tests", "__pycache__", ".pytest_cache"}


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, check=True).stdout


def skills():
    return sorted(d for d in os.listdir(REPO) if os.path.isfile(os.path.join(REPO, d, "SKILL.md")))


def package(name, out_dir):
    files = [f for f in git("ls-files", "-co", "--exclude-standard", "--", name).splitlines()
             if f and os.path.isfile(os.path.join(REPO, f)) and not SKIP_PARTS & set(f.split("/"))]
    if not files:
        sys.exit(f"{name}: no files")
    raw = git("log", "-1", "--date=format:%y-%m-%d", "--format=%cd-%H", "--", name).strip()
    if "-" in raw:
        date_part, sha = raw.rsplit("-", 1)
        version = f"{date_part}-{sha[:4].lower()}"
    else:
        version = git("rev-parse", "--short=4", "HEAD").strip()
    dirty = " (with uncommitted changes)" if git("status", "--porcelain", "--", name).strip() else ""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{name}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(os.path.join(REPO, f), f)
        z.writestr(f"{name}/VERSION", f"{version}{dirty}\n")
    print(f"{path}: {len(files)} files, version {version}{dirty}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("skill", nargs="*")
    p.add_argument("--all", action="store_true")
    p.add_argument("--out", default=os.path.join(REPO, "dist"))
    a = p.parse_args()
    names = skills() if a.all else a.skill
    if not names:
        p.error("name a skill or pass --all")
    for n in names:
        if n not in skills():
            sys.exit(f"{n}: not a skill folder")
        package(n, a.out)


if __name__ == "__main__":
    main()
