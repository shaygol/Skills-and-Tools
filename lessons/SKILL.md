---
name: lessons
description: Use for the lessons playbook (ספר לקחים) and agent rules - "add" a project's lessons to the private playbook, "upload" (publish) one lesson, private rule or private skill the user names to the public repository, "download" (assemble) all library rules plus the user's private rules into each agent's rules folder, or read the playbook before starting work.
---

# Lessons: playbook and rules

The skills repository holds two kinds of knowledge, found from its root (what `git -C <this skill's folder> rev-parse --show-toplevel` prints; this works when the skill folder is a link):

| Path | What it is | Public |
|---|---|---|
| `rules/` | The rules library: standalone rule files anyone can pick from, listed in `rules/README.md` | Yes |
| `private/` | The user's own repository, cloned into this git-ignored folder: `playbook.md`, `rules/`, `skills/` | No |

Data moves in three directions, one command each. The user may name the command (`/lessons add`) or describe it ("add this project's lessons", "publish what fits", "update my rules").

```
project --add--> private/playbook.md --upload--> rules/ (public PR)
                 private/rules/      --upload--> rules/ (public PR)
                 private/skills/     --upload--> <skill>/ (public PR)

rules/ (all) + private/rules/ --download--> ~/.claude/rules, ~/.gemini/config/rules
private/rules/ <--download (adopt)-- other rule files found in those folders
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
8. Reply with one line: lessons added and reinforced. Mention that `upload` can publish a general one if the user names it.

## upload: publish one item the user names

Runs only when the user names what to publish ("publish the lesson about retries", "publish my X skill"). Nothing else leaves `private/`.

1. **Find the item:** a playbook lesson, a `private/rules/` file or a `private/skills/` folder. If the name fits more than one, ask which.
2. **Prepare the public form:**
   - A lesson or rule: the rule only, in English, without the "Why:" story, "Seen in" counts, names or anything from step 4 of `add`, and without personal preferences (for example "answer in the user's language", not a specific language). Add it to an existing library file when one covers the topic; otherwise write a new file that stands alone.
   - A skill: copied as it is to `<skill>/` at the repository root. If that name is already used there, ask for a new one. Point out anything personal in it (names, paths, settings that belong in a config file).
3. **Show the result** and ask in a choice dialog, written in the language the user writes in (translate the preview when it differs from English): publish, edit (the user writes the change) or cancel.
4. **Publish:** add a new rule file to the catalog in `rules/README.md`, or a new skill to the skills table in `README.md`. Run `python tests/run_tests.py` from the repository root and fix every hit, then commit on a new branch and open a pull request. Do not merge it.
5. Reply with the PR link. For a skill, add that the private copy stays in `private/skills/` until the user deletes it after the merge; until then `tools/link-skills` links the public one and reports the private one.

## download: from the library into each agent

1. **Update both repositories** when their working trees are clean: `git pull` in the repository root (on its default branch) and in `private/`. If either has uncommitted changes or is on another branch, say so and continue without pulling it.
2. **Preview:** run `python <this skill's folder>/scripts/sync_rules.py --dry-run` and show the user what it would write, remove, detach or adopt. On the first run, or when it would detach a link or adopt files, ask before going on.
3. **Apply:** run it without `--dry-run`. It writes every library rule and `private/rules/` into `~/.claude/rules` and `~/.gemini/config/rules` (each in the format that agent reads), removes only files it wrote before, and moves any other rule file it finds there into `private/rules/` instead of deleting it. A file with the name of a rule being synced is taken over when its content is the same, and otherwise moved in as `<name>.from-<agent>.md`. If a file was adopted, commit it in the private repository and run the script again.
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
