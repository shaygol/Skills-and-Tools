# lessons

Keeps two kinds of agent knowledge in step: a private lessons playbook learned from real projects, and the public [rules library](../rules/README.md). The playbook and your own rules live in a private repository cloned into `private/`, which this repository ignores; the library is public. Data moves only through three commands:

| Command | Direction | What happens |
|---|---|---|
| `add` | project → private | The agent extracts a project's lessons, generalizes them and merges them into your playbook without duplicates |
| `upload` | private → public | The agent proposes lessons, private rules and private skills that fit the public library, and you choose each one: publish, edit or keep private. Chosen lessons and rules are rewritten as general rules, chosen skills are copied as they are, and all of them are opened as a pull request. Once it is merged, the next `upload` offers to delete the private copy of each published skill |
| `download` | public → each agent | `scripts/sync_rules.py` writes every library rule plus your private rules into `~/.claude/rules` and `~/.gemini/config/rules`, in the format each agent reads |

`download` keeps a list of the files it wrote in each agent folder and removes only those. Any other rule file it finds there (for example one an agent's own learning command wrote) is moved into `private/rules/`, so it becomes yours instead of being lost. One with the name of a library rule is kept as `<name>.from-<agent>.md`, unless it is an unchanged copy. Run `python scripts/sync_rules.py --dry-run` to see every change first.

Works with Claude, Gemini and other agents that can read files and use git; see the end of [SKILL.md](SKILL.md).

## Setup

1. Link the skill into your agents: `tools/link-skills.ps1` (Windows) or `tools/link-skills.sh`.
2. Create a private repository with this layout and clone it into `private/` in your clone of this repository:

   ```
   private/
   ├── playbook.md       your lessons; start from example-playbook.md
   ├── rules/            your own rules, one topic per file
   ├── skills/           your own skills, one folder each (linked by tools/link-skills)
   └── upload-log.md     decisions made by upload, so it does not ask twice
   ```

3. Run `download` (or `python lessons/scripts/sync_rules.py`) to fill each agent's rules folder.

To keep the playbook somewhere other than `private/playbook.md`, put a line `playbook: ~/path/to/playbook.md` in `~/.config/skills-and-tools/lessons.config.md`.

## Tests

`python tests/run_tests.py` runs the `sync_rules.py` tests on temporary folders, including detaching a link without touching what it points to.
