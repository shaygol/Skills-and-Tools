---
name: add-project-lessons
description: Use when asked to add a project's lessons to the shared lessons playbook (ספר לקחים), or to read it before starting work. Extracts lessons from the current project, generalizes them, and merges them into playbook.md (next to this file) without duplicates.
---

# Add project lessons to the shared playbook

The playbook is `playbook.md` in this skill's folder (`add-project-lessons/playbook.md` in the skills repository). It is public, so it holds only generic lessons: rules that would help any project, with no project, client, product or personal names. This skill works with any agent that can read files and use git (Claude, Gemini, Codex and others); see "Other agents" at the end.

## Steps

1. **Find the playbook.** It is `playbook.md` next to this `SKILL.md`. To change it you need a git clone of the skills repository; when this folder is linked from a clone (see the repository README), it already is one. Otherwise clone the repository. If you cannot reach the repository at all, ask the user for its location and stop.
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
8. **Project-specific notes** (names, numbers, what happened in which PR) do not go in this repository. If the user keeps a private lessons file or document, add them there; otherwise skip them.
9. **Run the privacy check** from the repository root: `python tests/run_tests.py`. It scans every published file for personal data and for the terms in the user's local private terms file. Fix every hit before committing.
10. **Commit on a branch and open a pull request** (or give the user the diff if you cannot push). The PR says how many lessons were added and how many existing ones were reinforced.
11. Reply with one line: what was added or reinforced, and the PR link.

## Reading the playbook before work

When starting work on a project, read the sections that fit the work (UI, backend, agents) and follow them. Mention a lesson only when it changes what you do.

## Other agents

The steps above are plain instructions; the frontmatter is only for agents that load skills by description.

- **Claude Code:** copy or symlink this folder into `~/.claude/skills/add-project-lessons/`.
- **Claude (claude.ai):** upload this folder as a skill.
- **Gemini CLI, Antigravity, Codex and others:** point the agent at this repository's `AGENTS.md`, or add a rule that says: "To add lessons to the lessons playbook, follow add-project-lessons/SKILL.md in the skills repository."
