# Skills-and-Tools

Skills for AI agents, a shared lessons playbook, and small tools.

## Skills

| Skill | What it does |
|---|---|
| [add-project-lessons](add-project-lessons/) | Extracts a project's lessons, generalizes them, and merges them into the shared [lessons playbook](lessons/playbook.md) without duplicates. |
| [job-kit](job-kit/) | Job applications: build a resume tailored to a posting, review a resume with a scored reviewer panel, and prepare the application (cover letter, tailoring note, interview and offer prep). Adapts per domain profile. |

## Using a skill

Each skill lives in its own folder with a `SKILL.md` and a README. Copy or symlink the folder into your skills directory (for Claude Code, `~/.claude/skills/<skill>/`), or upload it as a skill in Claude. Personal settings go in a config file outside this repository; see each skill's README. Gemini, Codex and other agents: see [AGENTS.md](AGENTS.md).

## Lessons

[`lessons/playbook.md`](lessons/playbook.md) holds generic lessons from real projects (product, engineering, working with agents) and a pre-launch checklist. Add to it with the add-project-lessons skill.

## Privacy check

The repository is public. `python tests/run_tests.py` scans every published file for emails, phone numbers, profile links and home-folder paths, and for the terms in your local private terms file (one per line, kept outside the repository: `private-terms.txt` next to your clone or `~/.config/skills-and-tools/private-terms.txt`). CI runs the generic part on every pull request. `--skills` also runs each skill's own tests.
