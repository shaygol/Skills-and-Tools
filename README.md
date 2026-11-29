# Skills-and-Tools

Skills for AI agents, a shared lessons playbook, and small tools.

## Skills

| Skill | What it does |
|---|---|
| [add-project-lessons](add-project-lessons/) | Extracts a project's lessons, generalizes them, and merges them into the shared [lessons playbook](add-project-lessons/playbook.md) without duplicates. |
| [firebase-auth-own-domain](firebase-auth-own-domain/) | Makes the Firebase Auth Google sign-in popup show the app's own domain on a Vercel-hosted app, in the order that keeps sign-in working. |
| [job-kit](job-kit/) | Job applications: build a resume tailored to a posting, review a resume with a scored reviewer panel, and prepare the application (cover letter, tailoring note, interview and offer prep). Adapts per domain profile. |
| [lan-device-identifier](lan-device-identifier/) | Lists and identifies the devices on your own home network from a Windows PC (MAC vendor, hostname, services) and flags risky open services, read-only. |
| [pdf-to-markdown](pdf-to-markdown/) | Converts PDFs to Markdown with an audit before and after the conversion. |

## Using a skill

This repository is the only copy of these skills. Agents link to it instead of keeping their own copies:

1. Clone the repository once, for example to `~/Code/Skills-and-Tools`. Edit skills only there, on a branch, through a pull request.
2. Link the skills into every agent on the computer: `tools\link-skills.ps1` on Windows (directory junctions, no admin rights) or `tools/link-skills.sh` on Linux and macOS. It covers Claude Code (`~/.claude/skills`), Antigravity / Gemini (`~/.gemini/config/skills`) and Codex (`~/.codex/skills`), and skips agents that are not installed. Run it again after `git pull` or after adding a skill. `-DryRun` / `--dry-run` only prints what it would do. It never deletes a real folder with the same name; it reports it so you can compare and remove it yourself.
3. Agents that cannot link (a skill uploaded to a Claude account): build a zip with `python tools/package_skill.py <skill>` (or `--all`) and upload `dist/<skill>.zip`. The zip has a `VERSION` file with the commit it was built from, so you can tell whether the uploaded copy is behind.

Personal settings go in a config file outside this repository; see each skill's README. Skills that belong to one project live in that project's own repository (for example in `.agents/skills/`, with short pointer files for other agents), not here. Gemini, Codex and other agents: see [AGENTS.md](AGENTS.md).

## Lessons

[`add-project-lessons/playbook.md`](add-project-lessons/playbook.md) holds generic lessons from real projects (product, engineering, working with agents) and a pre-launch checklist. Add to it with the add-project-lessons skill.

## Privacy check

The repository is public. `python tests/run_tests.py` scans every published file for emails, phone numbers, profile links and home-folder paths, and for the terms in your local private terms file (one per line, kept outside the repository: `private-terms.txt` next to your clone or `~/.config/skills-and-tools/private-terms.txt`). CI runs the generic part on every pull request. `--skills` also runs each skill's own tests.
