# Instructions for AI agents

This repository holds skills, a library of rule files and small tools. It is public.

- **Skills:** each folder with a `SKILL.md` is one skill. To use one, read its `SKILL.md` and follow it. The frontmatter (`name`, `description`) says when it applies.
- **Rules:** `rules/` is a library for other people to pick from. Each file covers one topic, stands alone and holds no personal preferences; list every file in `rules/README.md`.
- **Lessons playbook:** the user's playbook lives in `private/`, a separate private repository this one ignores; `lessons/SKILL.md` says how to use it. Read the sections that fit your task before starting UI, backend or agent work. Never commit anything from `private/` here: content reaches this repository only through the skill's `upload` command, for an item the user names.
- **Privacy:** never commit names, emails, phone numbers, employers, clients, private URLs, home-folder paths or secrets. Personal settings live in config files outside this repository. Before every commit run `python tests/run_tests.py` from the repository root and fix every hit. A skill with its own `tests/` folder has its own checks too (`python tests/run_tests.py --skills` runs them all).
- **Private skills:** the user's own skills live in `private/skills/<name>/`, in the private repository. `tools/link-skills` links them into every agent like the public ones, and skips one whose name a public skill already uses. Create a new personal skill there, change it there and commit it in the private repository, never here; a skill that belongs to one project stays in that project's repository.
- **One copy:** this repository is the only copy of these skills, and `private/skills/` of the private ones. Agents use them through links (`tools/link-skills.ps1` / `tools/link-skills.sh`) or a zip built by `tools/package_skill.py`. Never edit a linked or uploaded copy; change the skill in its source folder.
- **Changes:** work on a branch and open a pull request; do not push to `main`.
