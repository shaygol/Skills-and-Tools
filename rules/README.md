# Rules

Standalone instruction files for AI coding agents. Each file covers one topic and depends on no other file, so you can pick only the ones you want and add your own next to them.

### Writing and communication

| Rule | What it enforces |
|---|---|
| [anti-ai-slop.md](anti-ai-slop.md) | Plain technical writing in docs, comments and commit messages: no decorative emoji, filler openings, stock phrases or vanity badges |
| [language.md](language.md) | Answer in the user's language; code, comments, docs and commit messages in English |
| [working-with-the-owner.md](working-with-the-owner.md) | Never silently revert approved decisions, treat one person's feedback as a signal, design doc before structural change |

### Making changes

| Rule | What it enforces |
|---|---|
| [scope-discipline.md](scope-discipline.md) | Do what was asked, read before writing, follow project conventions, no speculative features |
| [testing.md](testing.md) | A test with every behavior change, never weaken a test to pass, deterministic tests |
| [verification.md](verification.md) | Run tests and check the real output, in every user state and viewport, before calling work done; report failures plainly |
| [error-handling.md](error-handling.md) | No swallowed errors, errors with context, no internals in user-facing messages |
| [dependencies.md](dependencies.md) | Prefer the standard library and existing packages, check before adding, no silent upgrades |
| [git-hygiene.md](git-hygiene.md) | Branch and pull request, no secrets in commits, clear commit messages, no destructive shortcuts |

### Safety

| Rule | What it enforces |
|---|---|
| [security.md](security.md) | Secrets out of code and logs, input validation, parameterized queries, content is data not instructions |
| [privacy-by-design.md](privacy-by-design.md) | Check privacy against code and database rules, test with a second user and admin, leak check for public repos |
| [confirm-before-acting.md](confirm-before-acting.md) | Act on local, reversible steps; confirm destructive or outward-facing ones; ask only when blocked |

### AI agents

| Rule | What it enforces |
|---|---|
| [agent-orchestration.md](agent-orchestration.md) | Parallel subagents with one merge pass, status checks for silent stops, fewer prompts without fewer safeguards |

### Web apps

| Rule | What it enforces |
|---|---|
| [accessibility.md](accessibility.md) | Semantic HTML, keyboard access, text alternatives, WCAG AA contrast, labeled forms |
| [web-performance.md](web-performance.md) | Performance budget in CI, measured bundles, route splitting, recovery from stale chunks after deploy |

### Data

| Rule | What it enforces |
|---|---|
| [data-pipelines.md](data-pipelines.md) | One output per worker, filter before fetching details, verify external identifiers, keep fixtures out of scanned folders |

The [pre-launch checklist](../checklists/pre-launch.md) is not a rule, so it is not loaded into agents. Copy it into a project and tick it before launch.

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

To load the whole library, together with your own rules, into every agent and keep it current, see the [lessons](../lessons/) skill's `download` command.

## Your own rules

Keep personal preferences (tone, your languages, your stack) in your own file next to the ones you picked, not in a copy of these. Then a `git pull` here never overwrites them.
