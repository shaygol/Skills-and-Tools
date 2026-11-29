#!/usr/bin/env bash
# Links every skill in this repository into each agent's skills folder (Linux / macOS, e.g. a Raspberry Pi).
# The repository stays the only copy. Run again after `git pull`. Use --dry-run to only print.
# A real folder with the same name is never deleted: it is reported and skipped.
set -euo pipefail
dry=0; [ "${1:-}" = "--dry-run" ] && dry=1
repo="$(cd "$(dirname "$0")/.." && pwd)"
targets=("$HOME/.claude/skills" "$HOME/.gemini/config/skills" "$HOME/.codex/skills")
for t in "${targets[@]}"; do
  [ -d "$(dirname "$t")" ] || { echo "skip $t (agent not installed)"; continue; }
  [ -d "$t" ] || { [ $dry = 1 ] && echo "would create $t" || mkdir -p "$t"; }
  for d in "$repo"/*/; do
    [ -f "$d/SKILL.md" ] || continue
    name="$(basename "$d")"; src="${d%/}"; link="$t/$name"
    if [ -L "$link" ]; then
      [ "$(readlink "$link")" = "$src" ] && { echo "ok   $link"; continue; }
      [ $dry = 1 ] && { echo "would relink $link -> $src"; continue; }
      rm "$link"
    elif [ -e "$link" ]; then
      echo "keep $link (a real folder, not a link). Compare it with $src and remove it yourself." >&2; continue
    fi
    [ $dry = 1 ] && echo "would link $link -> $src" || { ln -s "$src" "$link"; echo "link $link -> $src"; }
  done
done
