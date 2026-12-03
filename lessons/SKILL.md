---
name: lessons
description: Use for the lessons playbook (ספר לקחים) and agent rules - "add" a project's lessons to the private playbook, "upload" lessons, private rules or private skills to the public library after the user picks them, "download" (assemble) all library rules plus the user's private rules into each agent's rules folder, or read the playbook before starting work.
---

# Lessons: playbook and rules

The skills repository holds two kinds of knowledge, found from its root (what `git -C <this skill's folder> rev-parse --show-toplevel` prints; this works when the skill folder is a link):

| Path | What it is | Public |
|---|---|---|
| `rules/` | The rules library: standalone rule files anyone can pick from, listed in `rules/README.md` | Yes |
| `private/` | The user's own repository, cloned into this git-ignored folder: `playbook.md`, `rules/`, `skills/`, `upload-log.md` | No |

Data moves in three directions, one command each. The user may name the command (`/lessons add`) or describe it ("add this project's lessons", "publish what fits", "update my rules").

```
project --add--> private/playbook.md --upload--> rules/ (public PR)
                 private/rules/      <--download-- rules/ (all)
                        \--download--> ~/.claude/rules, ~/.gemini/config/rules
```

If `private/` does not exist, the user has not set up a private repository yet: say so, point to [README.md](README.md), and stop. To keep the playbook somewhere else, `~/.config/skills-and-tools/lessons.config.md` may hold a line `playbook: <path>`, which overrides `private/playbook.md`.

## add: a project's lessons into the playbook

1. **Read the playbook** to learn its sections and the lessons already there. [example-playbook.md](example-playbook.md) shows the format.
2. **Gather the project's history** from whatever you have: project memory or notes, chat threads, specs and reports, the README, docs, commit and PR history, and lessons files other agents wrote.
3. **Extract** decisions and why, recurring bugs, what worked, what to avoid, and how the owner likes to work.
4. **Generalize each lesson.** Write the rule so it applies to any project, then one short "Why:" with the failure that taught it. Remove project, product, client and people's names, URLs, hostnames, file paths, ticket numbers, identifying numbers (unless the number is the lesson), secrets and user content. A lesson that only makes sense with the specifics stays with the project.
5. **Merge without duplicates.** If a lesson in the same section says the same thing, raise its "Seen in" count by one and sharpen the wording; otherwise add it at the end of the fitting section with "Seen in: 1". A checklist item is added only if it is a yes/no check.
6. **Mark anything not verified** against real behavior as "(not verified)". Update the "Last updated" date.
7. **Commit in the private repository** (`git -C private ...`): directly on its default branch, unless `private/README.md` says to use pull requests. Never commit playbook content in the public repository.
8. Reply with one line: lessons added and reinforced. Mention that `upload` can propose the general ones for the public library.

## upload: from private to the public library

Nothing leaves `private/` without the user choosing it, item by item.

1. **Find candidates:** playbook lessons, `private/rules/` files (including rules another agent wrote there) and `private/skills/` folders that are not yet listed in `private/upload-log.md`. Skip lessons that are personal preferences, tied to one product, or too narrow to be a rule.
2. **Draft the public form of each candidate:** the rule only, in English, without the "Why:" story, "Seen in" counts, names or anything from step 4 of `add`. Group related candidates into one file per topic, or into an existing library file when it fits. Each file stands alone and has no personal preferences (for example "answer in the user's language", not a specific language).
3. **Ask the user about each file** in a choice dialog, written in the language the user writes in (translate the preview when it differs from English): publish as is, keep private, or edit (the user writes the change). Default to keeping private. If a published file would include a lesson whose topic the user kept private in the same round, point it out.
   A skill is not rewritten: show its `SKILL.md` and list its files, and ask the same way. Point out anything personal in it (names, paths, settings that belong in a config file).
4. **Record every decision** in `private/upload-log.md`, one line per lesson, rule or skill: its title, then `public: rules/<file>`, `public: <skill>/` or `private`. Commit it in the private repository.
5. **Publish** what was chosen: write or extend the files in `rules/`, add each new file to the catalog in `rules/README.md`, copy each chosen skill to `<skill>/` at the repository root and add it to the skills table in `README.md`, run `python tests/run_tests.py` from the repository root and fix every hit, then commit on a new branch and open a pull request. Do not merge it.
6. Reply with what was published, what stayed private, and the PR link. After the pull request is merged, delete each published skill from `private/skills/` and commit that in the private repository, so only one copy remains.

## download: from the library into each agent

1. **Update both repositories** when their working trees are clean: `git pull` in the repository root (on its default branch) and in `private/`. If either has uncommitted changes or is on another branch, say so and continue without pulling it.
2. **Preview:** run `python <this skill's folder>/scripts/sync_rules.py --dry-run` and show the user what it would write, remove, detach or adopt. On the first run, or when it would detach a link or adopt files, ask before going on.
3. **Apply:** run it without `--dry-run`. It writes every library rule and `private/rules/` into `~/.claude/rules` and `~/.gemini/config/rules` (each in the format that agent reads), removes only files it wrote before, and moves any other rule file it finds there into `private/rules/` instead of deleting it. If a file was adopted, commit it in the private repository and run the script again.
4. If writing to an agent's folder is refused, give the user the command to run and stop.
5. Reply with the number of rules per agent and anything adopted.

Every library rule is loaded. Someone who wants only some of them copies those by hand instead (see `rules/README.md`); a private rule with the same name as a library rule stops the run.

## Reading the playbook before work

When starting work on a project, read the playbook sections that fit the work (UI, backend, agents) and follow them. Mention a lesson only when it changes what you do.

## Other agents

The steps are plain instructions; the frontmatter is only for agents that load skills by description.

- **Claude Code and Antigravity / Gemini:** link this folder into their skills folders with `tools/link-skills.ps1` or `tools/link-skills.sh`.
- **Claude (claude.ai):** upload this folder as a skill. `add` and `upload` need the repositories, so give their location in the conversation.
- **Codex and others:** point the agent at the repository's `AGENTS.md`. `download` does not write Codex's single `AGENTS.md` file.
