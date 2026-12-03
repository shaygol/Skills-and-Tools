---
name: add-project-lessons
description: Use when asked to add a project's lessons to the lessons playbook (ספר לקחים), or to read it before starting work. Extracts lessons from the current project, generalizes them, and merges them into the user's playbook without duplicates.
---

# Add project lessons to the playbook

The playbook is a Markdown file of lessons learned across projects: rules that would help any project, each with the failure that taught it, plus a pre-launch checklist. It belongs to the user and lives outside this skill, usually in a private git repository. [example-playbook.md](example-playbook.md) shows the format. This skill works with any agent that can read files and use git (Claude, Gemini, Codex and others); see "Other agents" at the end.

## Steps

1. **Find the playbook.** Use the first that exists: (a) `private/playbook.md` in the skills repository clone, the root being what `git -C <this skill's folder> rev-parse --show-toplevel` prints (this works when the skill folder is a link; `private/` is git-ignored, so it is usually a private repository cloned there); (b) the path on the `playbook:` line of `~/.config/skills-and-tools/add-project-lessons.config.md`, with `~` expanded to the home folder. If neither exists, ask the user where the playbook is, or whether to start one from `example-playbook.md`, and stop until you have a path.
2. **Read the playbook first,** to learn its sections and the lessons already there.
3. **Gather the project's history** from whatever you have: project memory or notes, chat threads, specs and reports, the repository README, docs, commit and PR history, and lessons files other agents wrote (for example a `lessons-learned.md`).
4. **Extract** decisions and why, recurring bugs, what worked, what to avoid, and how the owner likes to work.
5. **Generalize each lesson.** Write the rule so it applies to any project, then one short "Why:" with the failure that taught it. Remove:
   - project, product, client and company names, and people's names or handles;
   - URLs, hostnames, file paths, PR or ticket numbers, and IDs;
   - numbers that identify the project (user counts, revenue, test counts) unless the number is the lesson (for example "tap targets at least 44px");
   - secrets and user content.
   A lesson that only makes sense with the specifics is not generic: leave it out of the playbook (see step 8).
6. **Merge without duplicates.** For each lesson, look for one that says the same thing in the same section. If it exists, raise its "Seen in" count by one and sharpen the wording if the new case adds something; do not add a second line. Otherwise add it at the end of the fitting section with "Seen in: 1". A checklist item is added only if it is a yes/no check.
7. **Mark anything not verified** against real behavior as "(not verified)". Update the "Last updated" date.
8. **Project-specific notes** (names, numbers, what happened in which PR) stay with the project. If the user keeps a project lessons file, add them there; otherwise skip them.
9. **Run the playbook repository's checks,** if it has any (for example `python tests/run_tests.py`), and fix every hit before committing.
10. **Commit on a branch and open a pull request** in the playbook's repository, or commit directly if the user works that way there. If you cannot push, give the user the diff. Say how many lessons were added and how many existing ones were reinforced.
11. Reply with one line: what was added or reinforced, and the PR or commit.

## Reading the playbook before work

Find the playbook as in step 1. When starting work on a project, read the sections that fit the work (UI, backend, agents) and follow them. Mention a lesson only when it changes what you do.

## Other agents

The steps above are plain instructions; the frontmatter is only for agents that load skills by description.

- **Claude Code:** link this folder into `~/.claude/skills/add-project-lessons/` (`tools/link-skills.ps1` or `tools/link-skills.sh` in the skills repository).
- **Claude (claude.ai):** upload this folder as a skill, and give the playbook's location in the conversation.
- **Gemini CLI, Antigravity, Codex and others:** point the agent at the skills repository's `AGENTS.md`, or add a rule that says: "To add lessons to the lessons playbook, follow add-project-lessons/SKILL.md in the skills repository."
