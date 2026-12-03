# add-project-lessons

Keeps a lessons playbook: generic rules learned from real projects. Ask your agent "add this project's lessons to the lessons playbook" and it extracts the lessons, strips anything project-specific or personal, merges them into your playbook without duplicates, runs that repository's checks and opens a pull request. Agents can also read the playbook before starting work, so past failures are not repeated.

The playbook is your own file, kept outside this skill (a private repository works well). [`example-playbook.md`](example-playbook.md) shows the format: sections of numbered lessons, each a rule with the failure that taught it and a "Seen in" count, and a yes/no pre-launch checklist.

Works with Claude, Gemini, Codex and other agents that can read files and use git. See the end of [SKILL.md](SKILL.md) for how each one loads it.

## Setup

1. Install the skill (Claude: link or copy this folder into your skills directory, or upload it; other agents: see `AGENTS.md` at the repository root).
2. Create your playbook, for example by copying `example-playbook.md` into a private repository.
3. Tell the skill where it is: create `add-project-lessons.config.md` in `~/.config/skills-and-tools/` or next to your clone of this repository, with one line:

   ```
   playbook: ~/path/to/playbook.md
   ```

   Without it, the agent asks for the path.
