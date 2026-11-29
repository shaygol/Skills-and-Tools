# add-project-lessons

Keeps a shared lessons playbook: generic rules learned from real projects. Ask your agent "add this project's lessons to the lessons playbook" and it extracts the lessons, strips anything project-specific or personal, merges them into [`lessons/playbook.md`](../lessons/playbook.md) without duplicates, runs the repository's privacy check and opens a pull request.

Works with Claude, Gemini, Codex and other agents that can read files and use git. See the end of [SKILL.md](SKILL.md) for how each one loads it.

## Setup

1. Install the skill (Claude: copy this folder into your skills directory or upload it; other agents: see `AGENTS.md` at the repository root).
2. Optional but recommended: create a private terms file outside the repository (`private-terms.txt` next to your clone, or `~/.config/skills-and-tools/private-terms.txt`) with one term per line: your name, employer, city, phone, project and client names. The privacy check fails if any of them shows up in the repository.
