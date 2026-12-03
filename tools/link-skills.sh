#!/usr/bin/env bash
# Links every skill in this repository, and your own skills in private/skills/, into each agent's skills
# folder (Linux / macOS, e.g. a Raspberry Pi).
# The repository stays the only copy. Run again after `git pull`. Use --dry-run to only print.
# A real folder with the same name is never deleted: it is reported and skipped.
# A private skill with the same name as a public one is reported and not linked.
# A link into this repository whose skill folder no longer exists (e.g. after a rename) is removed.
set -euo pipefail
dry=0; [ "${1:-}" = "--dry-run" ] && dry=1
repo="$(cd "$(dirname "$0")/.." && pwd)"
targets=("$HOME/.claude/skills" "$HOME/.gemini/config/skills" "$HOME/.codex/skills")
for t in "${targets[@]}"; do
  [ -d "$(dirname "$t")" ] || { echo "skip $t (agent not installed)"; continue; }
  [ -d "$t" ] || { [ $dry = 1 ] && echo "would create $t" || mkdir -p "$t"; }
  for d in "$repo"/*/ "$repo"/private/skills/*/; do
    [ -f "$d/SKILL.md" ] || continue
    name="$(basename "$d")"; src="${d%/}"; link="$t/$name"
    case "$d" in "$repo"/private/skills/*)
      [ -f "$repo/$name/SKILL.md" ] && {
        echo "skip private skill $name: a public skill has the same name. If you published it, delete the private copy (lessons upload offers to); otherwise rename one of them." >&2; continue; } ;;
    esac
    if [ -L "$link" ]; then
      [ "$(readlink "$link")" = "$src" ] && { echo "ok   $link"; continue; }
      [ $dry = 1 ] && { echo "would relink $link -> $src"; continue; }
      rm "$link"
    elif [ -e "$link" ]; then
      echo "keep $link (a real folder, not a link). Compare it with $src and remove it yourself." >&2; continue
    fi
    [ $dry = 1 ] && echo "would link $link -> $src" || { ln -s "$src" "$link"; echo "link $link -> $src"; }
  done
  [ -d "$t" ] || continue
  for link in "$t"/*; do
    [ -L "$link" ] || continue
    dest="$(readlink "$link")"
    case "$dest" in "$repo"/*) ;; *) continue ;; esac
    [ -e "$dest" ] && continue
    [ $dry = 1 ] && echo "would remove stale link $link -> $dest" || { rm "$link"; echo "removed stale link $link -> $dest"; }
  done
done
