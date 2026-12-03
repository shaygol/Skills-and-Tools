# Rules

Standalone instruction files for AI coding agents. Each file covers one topic and depends on no other file, so you can pick only the ones you want and add your own next to them.

| Rule | What it enforces |
|---|---|
| [anti-ai-slop.md](anti-ai-slop.md) | Plain technical writing in docs, comments and commit messages: no decorative emoji, filler openings, stock phrases or vanity badges |
| [language.md](language.md) | Answer in the user's language; code, comments, docs and commit messages in English |
| [verification.md](verification.md) | Run tests and check the real output before calling work done; report failures plainly |
| [git-hygiene.md](git-hygiene.md) | Branch and pull request, no secrets in commits, clear commit messages, no destructive shortcuts |

## Install

Copy or link the files you picked. Linking keeps them current after `git pull`.

- **Claude Code:** every `.md` file in `~/.claude/rules/` applies to all projects; `.claude/rules/` inside a project applies to that project only.

  ```powershell
  # Windows: a symbolic link needs Developer Mode (or an admin shell)
  New-Item -ItemType SymbolicLink -Path "$HOME\.claude\rules\verification.md" -Target "$PWD\rules\verification.md"
  # Without Developer Mode, copy instead and copy again after git pull
  Copy-Item rules\verification.md "$HOME\.claude\rules\"
  ```

  ```sh
  # Linux and macOS
  ln -s "$PWD/rules/verification.md" ~/.claude/rules/verification.md
  ```

- **Codex, Gemini CLI, Antigravity and other agents that read one instructions file:** append the files you picked to it, for example `~/.codex/AGENTS.md` or `~/.gemini/GEMINI.md`.

  ```sh
  cat rules/verification.md rules/git-hygiene.md >> ~/.codex/AGENTS.md
  ```

To keep a personal selection in step with this library across agents, see the [lessons](../lessons/) skill's `download` command.

## Your own rules

Keep personal preferences (tone, your languages, your stack) in your own file next to the ones you picked, not in a copy of these. Then a `git pull` here never overwrites them.
