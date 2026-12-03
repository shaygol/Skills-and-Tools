#!/usr/bin/env python3
"""Assemble each agent's global rules folder from the public library and your private rules.

    python lessons/scripts/sync_rules.py --dry-run   # print every change, change nothing
    python lessons/scripts/sync_rules.py             # apply

Sources, relative to the skills repository root:
    rules/*.md              the public library (README.md is not a rule)
    private/subscribed.txt  library rules you use, one name per line (`verification` or `verification.md`)
    private/rules/*.md      your own rules

Targets (an agent is skipped when its folder does not exist):
    claude  ~/.claude/rules           plain Markdown; Antigravity-only frontmatter keys are removed
    gemini  ~/.gemini/config/rules    each file starts with frontmatter that has `trigger` and `description`,
                                      because Antigravity silently ignores a rules file without them

Safety:
    - A target that is a link or junction is detached (the link only, never what it points to) and replaced
      by a real folder.
    - Each target keeps `.lessons-sync.json`, the list of files this script wrote. Only those are ever
      removed. Any other .md file in the target (for example one an agent wrote there) is moved into
      private/rules/ so it becomes one of your rules; nothing is deleted.
    - A file name that exists both in the subscribed library rules and in private/rules/ stops the run
      before anything changes.
Standard library only.
"""
import argparse, json, os, re, shutil, sys

MANIFEST = ".lessons-sync.json"
GEMINI_ONLY_KEYS = ("trigger", "description", "globs", "glob")


def default_repo():
    # realpath resolves the junction or symlink an agent loads the skill through.
    here = os.path.dirname(os.path.realpath(__file__))
    return os.path.dirname(os.path.dirname(here))


def default_targets():
    home = os.path.expanduser("~")
    return {"claude": os.path.join(home, ".claude", "rules"),
            "gemini": os.path.join(home, ".gemini", "config", "rules")}


# ---------- frontmatter ----------

def split_frontmatter(text):
    """Return (frontmatter lines or None, body)."""
    text = text.replace("\r\n", "\n")
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[4:end].split("\n") if end > 4 else [], text[end + 5:]
    return None, text


def fm_key(line):
    m = re.match(r"^([A-Za-z_][\w-]*)\s*:", line)
    return m.group(1) if m else None


def title_of(body, fallback):
    for line in body.split("\n"):
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def for_claude(text, name):
    fm, body = split_frontmatter(text)
    if fm is None:
        return body
    kept = [l for l in fm if l.strip() and fm_key(l) not in GEMINI_ONLY_KEYS]
    return ("---\n" + "\n".join(kept) + "\n---\n" + body) if kept else body.lstrip("\n")


def for_gemini(text, name):
    fm, body = split_frontmatter(text)
    fm = [l for l in (fm or []) if l.strip()]
    keys = {fm_key(l) for l in fm}
    if "trigger" not in keys:
        fm.insert(0, "trigger: always_on")
    if "description" not in keys:
        fm.insert(1, "description: " + json.dumps(title_of(body, name[:-3]), ensure_ascii=False))
    return "---\n" + "\n".join(fm) + "\n---\n" + body


FORMATS = {"claude": for_claude, "gemini": for_gemini}


# ---------- sources ----------

def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def md_files(folder):
    if not os.path.isdir(folder):
        return []
    return sorted(f for f in os.listdir(folder)
                  if f.endswith(".md") and f != "README.md" and os.path.isfile(os.path.join(folder, f)))


def subscribed_names(path):
    if not os.path.isfile(path):
        return []
    names = []
    for line in read(path).splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.append(line if line.endswith(".md") else line + ".md")
    return names


def collect(repo, log):
    """Return {file name: source path}. Exits on a name collision."""
    library, private = os.path.join(repo, "rules"), os.path.join(repo, "private")
    wanted = {}
    for name in subscribed_names(os.path.join(private, "subscribed.txt")):
        src = os.path.join(library, name)
        if os.path.isfile(src) and name != "README.md":
            wanted[name] = src
        else:
            log(f"warning: subscribed rule {name} is not in rules/; skipped")
    clashes = [n for n in md_files(os.path.join(private, "rules")) if n in wanted]
    if clashes:
        sys.exit("error: these names are both subscribed library rules and private rules: "
                 + ", ".join(clashes) + ". Rename the private file or unsubscribe. Nothing was changed.")
    for name in md_files(os.path.join(private, "rules")):
        wanted[name] = os.path.join(private, "rules", name)
    return wanted


# ---------- targets ----------

def is_link(path):
    return os.path.islink(path) or (hasattr(os.path, "isjunction") and os.path.isjunction(path))


def detach(path):
    """Remove a link or junction itself. Never touches what it points to."""
    if hasattr(os.path, "isjunction") and os.path.isjunction(path):
        os.rmdir(path)
    else:
        try:
            os.unlink(path)
        except (IsADirectoryError, PermissionError):
            os.rmdir(path)  # a Windows directory symlink


def free_name(folder, name, agent):
    if not os.path.exists(os.path.join(folder, name)):
        return name
    stem, n = name[:-3], 1
    while True:
        candidate = f"{stem}.from-{agent}{'' if n == 1 else n}.md"
        if not os.path.exists(os.path.join(folder, candidate)):
            return candidate
        n += 1


def sync_target(agent, target, wanted, repo, dry, log):
    fmt = FORMATS[agent]
    private_rules = os.path.join(repo, "private", "rules")
    act = (lambda msg: log("would " + msg)) if dry else (lambda msg: log(msg))
    previous = []

    if is_link(target):
        act(f"detach link {target} (only the link; what it points to is kept)")
        if not dry:
            detach(target)
    elif os.path.isdir(target):
        mpath = os.path.join(target, MANIFEST)
        if os.path.isfile(mpath):
            previous = json.loads(read(mpath)).get("files", [])
        for name in sorted(os.listdir(target)):
            path = os.path.join(target, name)
            if name == MANIFEST or name in previous or not os.path.isfile(path):
                continue
            if not name.endswith(".md"):
                log(f"note: {path} is not a rule file; left as is")
                continue
            dest = free_name(private_rules, name, agent)
            act(f"adopt {path} -> private/rules/{dest}")
            if not dry:
                os.makedirs(private_rules, exist_ok=True)
                shutil.move(path, os.path.join(private_rules, dest))
            if name in wanted or dest != name:
                log(f"note: adopted {name} as private/rules/{dest}; run again to include it")

    if not dry:
        os.makedirs(target, exist_ok=True)
    for name, src in sorted(wanted.items()):
        out = fmt(read(src), name)
        dest = os.path.join(target, name)
        if os.path.isfile(dest) and name in previous and read(dest).replace("\r\n", "\n") == out:
            continue
        act(f"write {dest}")
        if not dry:
            with open(dest, "w", encoding="utf-8", newline="\n") as f:
                f.write(out)
    for name in previous:
        if name not in wanted and os.path.isfile(os.path.join(target, name)):
            act(f"remove {os.path.join(target, name)} (no longer subscribed or private)")
            if not dry:
                os.remove(os.path.join(target, name))
    if not dry:
        with open(os.path.join(target, MANIFEST), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"files": sorted(wanted)}, f, indent=2)
            f.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="print every change, change nothing")
    ap.add_argument("--repo", default=default_repo(), help="skills repository root (default: from this script's location)")
    ap.add_argument("--target", action="append", metavar="AGENT=PATH",
                    help="override a target, e.g. claude=/tmp/rules (repeatable; claude or gemini)")
    a = ap.parse_args(argv)

    repo = os.path.abspath(a.repo)
    if not os.path.isdir(os.path.join(repo, "rules")):
        sys.exit(f"error: {repo} has no rules/ folder; pass --repo")
    if not os.path.isdir(os.path.join(repo, "private")):
        sys.exit(f"error: {repo} has no private/ folder; see lessons/README.md")
    targets = default_targets()
    if a.target:
        targets = {}
        for t in a.target:
            agent, _, path = t.partition("=")
            if agent not in FORMATS or not path:
                sys.exit(f"error: --target must be claude=PATH or gemini=PATH, got {t}")
            targets[agent] = path

    log = print
    wanted = collect(repo, log)
    for agent, target in targets.items():
        if not os.path.isdir(os.path.dirname(target)):
            log(f"skip {agent}: {os.path.dirname(target)} does not exist (agent not installed)")
            continue
        log(f"== {agent}: {target}")
        sync_target(agent, target, wanted, repo, a.dry_run, log)
    log(f"{len(wanted)} rule files" + (" (dry run, nothing changed)" if a.dry_run else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
