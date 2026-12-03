# Skills-and-Tools

Skills for AI agents, a library of rule files to pick from, and small tools.

## Skills

| Skill | What it does |
|---|---|
| [lessons](lessons/) | Keeps a private lessons playbook and the public rules library in step: `add` a project's lessons to the playbook, `upload` chosen ones to the library, `download` subscribed rules into each agent ([format example](lessons/example-playbook.md)). |
| [job-kit](job-kit/) | Job applications: triage searches/careers/Telegram/WhatsApp into a ranked shortlist, build and review tailored resumes with a 6-reviewer panel, prepare cover letters and interview prep, and track outreach and applications. |
| [lan-device-identifier](lan-device-identifier/) | Lists and identifies the devices on your own home network from a Windows PC (MAC vendor, hostname, services) and flags risky open services, read-only. |
| [pdf-to-markdown](pdf-to-markdown/) | Converts PDFs to Markdown with an audit before and after the conversion. |

## Rules

[`rules/`](rules/) holds standalone instruction files for agents (writing, testing, security, scope, error handling, accessibility and more). Each covers one topic; pick the ones you want. See [rules/README.md](rules/README.md) for the list and how to install them.

## Using a skill

This repository is the only copy of these skills. Agents link to it instead of keeping their own copies:

1. Clone the repository once, for example to `~/Code/Skills-and-Tools`. Edit skills only there, on a branch, through a pull request.
2. Link the skills into every agent on the computer: `tools\link-skills.ps1` on Windows (directory junctions, no admin rights) or `tools/link-skills.sh` on Linux and macOS. It covers Claude Code (`~/.claude/skills`), Antigravity / Gemini (`~/.gemini/config/skills`) and Codex (`~/.codex/skills`), and skips agents that are not installed. Run it again after `git pull` or after adding a skill. `-DryRun` / `--dry-run` only prints what it would do. It never deletes a real folder with the same name; it reports it so you can compare and remove it yourself.
3. Agents that cannot link (a skill uploaded to a Claude account): build a zip with `python tools/package_skill.py <skill>` (or `--all`) and upload `dist/<skill>.zip`. The zip has a `VERSION` file with the commit it was built from, so you can tell whether the uploaded copy is behind.

Personal settings go in a config file outside this repository; see each skill's README. Skills that belong to one project live in that project's own repository (for example in `.agents/skills/`, with short pointer files for other agents), not here. Gemini, Codex and other agents: see [AGENTS.md](AGENTS.md).

## Privacy check

The repository is public. `python tests/run_tests.py` scans every published file for emails, phone numbers, profile links and home-folder paths, and for the terms in your local private terms file (one per line, kept outside the repository: `private-terms.txt` next to your clone or `~/.config/skills-and-tools/private-terms.txt`). CI runs the generic part on every pull request. `--skills` also runs each skill's own tests.
