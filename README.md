# Skills-and-Tools

Skills for AI agents, a library of rule files to pick from, and small tools. One clone serves every agent on the computer (Claude Code, Antigravity / Gemini, Codex) through links. A private repository cloned inside it adds personal knowledge; `.gitignore` and a privacy check keep it out of this repository.

## How it fits together

```
Skills-and-Tools/            this repository (public)
├── <skill>/                 one folder per skill: SKILL.md, scripts, tests
├── rules/                   the rules library: standalone rule files, one topic each
├── checklists/              checklists to copy into a project; not loaded into agents
├── tools/                   link the skills into each agent, package a skill as a zip
├── tests/                   privacy check over every published file
└── private/                 git-ignored: your own private repository, cloned here
    ├── playbook.md          lessons from your projects
    ├── rules/               your own rules
    └── skills/              your own skills, linked into agents like the public ones
```

Three layers, each changed in one way only:

| Layer | Where | Who sees it | How it changes |
|---|---|---|---|
| Library | skills and `rules/` in this repository | Everyone | Pull requests here |
| Personal | `private/` | Only you | Commits to your private repository |
| Agent folders | `~/.claude/skills`, `~/.claude/rules`, `~/.gemini/config/...` | Each agent | Generated: `tools/link-skills` for skills, `lessons download` for rules |

```mermaid
flowchart LR
  P["Project history"] -->|"lessons add"| PB["private/playbook.md"]
  PB -->|"lessons upload (one item you name)"| L["rules/ library"]
  PR["private/rules/"] -->|"lessons upload"| L
  L -->|"lessons download (all rules)"| A["Agent rules folders"]
  PR -->|"lessons download"| A
  A -->|"lessons download (adopts rule files it did not write)"| PR
  S["Skill folders"] -->|"tools/link-skills"| AS["Agent skills folders"]
  PS["private/skills/"] -->|"tools/link-skills"| AS
  PS -->|"lessons upload"| S
```

Design choices:

- **`private/` is a separate repository, not a fork or a submodule.** The two histories never meet, and this repository records nothing about it. `private/` is git-ignored, so a normal `git add` skips it, and the privacy check fails if any file under it is tracked (for example after `git add -f`). Content reaches the library only through `lessons upload`, for one item you name, then a pull request and the privacy check.
- **Agent folders are generated, not edited.** Run `lessons download` after changing your rules or after `git pull`; it loads every library rule, so a new one reaches your agents without any list to update. A rule an agent writes there by itself (for example with Antigravity's `/learn`) is moved into `private/rules/` on the next download instead of being deleted.
- **Your own skills live in `private/skills/`.** `tools/link-skills` links them like the public ones, so every agent sees them, and `lessons upload` can publish one here. A private skill with the same name as a public one is reported and not linked.
- **Each agent gets the format it reads.** Antigravity ignores rule files without `trigger` frontmatter, so its copies get one; Claude Code gets plain Markdown.

Without a `private/` folder everything public still works: link the skills, and copy the rules you want from `rules/`.

## Skills

| Skill | What it does |
|---|---|
| [lessons](lessons/) | Keeps a private lessons playbook and the public rules library in step: `add` a project's lessons to the playbook, `upload` one you name to the library, `download` the library and your rules into each agent ([format example](lessons/example-playbook.md)). |
| [job-kit](job-kit/) | Job applications: triage searches/careers/Telegram/WhatsApp into a ranked shortlist, build and review tailored resumes with a 6-reviewer panel, prepare cover letters and interview prep, and track outreach and applications. |
| [lan-device-identifier](lan-device-identifier/) | Lists and identifies the devices on your own home network from a Windows PC (MAC vendor, hostname, services) and flags risky open services, read-only. |
| [pdf-to-markdown](pdf-to-markdown/) | Converts PDFs to Markdown with an audit before and after the conversion. |

## Rules

[`rules/`](rules/) holds standalone instruction files for agents (writing, testing, security, scope, error handling, accessibility and more). Each covers one topic; pick the ones you want. See [rules/README.md](rules/README.md) for the list and how to install them by hand, or run `lessons download` to load all of them with your own rules.

## Using a skill

This repository is the only copy of these skills. Agents link to it instead of keeping their own copies:

1. Clone the repository once, for example to `~/Code/Skills-and-Tools`. Edit skills only there, on a branch, through a pull request.
2. Link the skills into every agent on the computer: `tools\link-skills.ps1` on Windows (directory junctions, no admin rights) or `tools/link-skills.sh` on Linux and macOS. It covers Claude Code (`~/.claude/skills`), Antigravity / Gemini (`~/.gemini/config/skills`) and Codex (`~/.codex/skills`), and skips agents that are not installed. It also links the skills in `private/skills/`, if that folder exists. Run it again after `git pull` or after adding a skill. `-DryRun` / `--dry-run` only prints what it would do. It never deletes a real folder with the same name; it reports it so you can compare and remove it yourself.
3. Agents that cannot link (a skill uploaded to a Claude account): build a zip with `python tools/package_skill.py <skill>` (or `--all`) and upload `dist/<skill>.zip`. The zip has a `VERSION` file with the commit it was built from, so you can tell whether the uploaded copy is behind.

Personal settings go in a config file outside this repository; see each skill's README. Skills that belong to one project live in that project's own repository (for example in `.agents/skills/`, with short pointer files for other agents), not here. Gemini, Codex and other agents: see [AGENTS.md](AGENTS.md).

## Privacy check

The repository is public. `python tests/run_tests.py` scans every published file for emails, phone numbers, profile links and home-folder paths, and for the terms in your local private terms file (one per line, kept outside the repository: `private-terms.txt` next to your clone or `~/.config/skills-and-tools/private-terms.txt`). `private/` is not scanned: git ignores it, so it is never published. Public reference data that lists organizations by name (`PUBLIC_DATA_FILES` in `tests/test_privacy.py`) skips the private-terms check only. CI runs the generic part on every pull request. `--skills` also runs each skill's own tests.
