# Scope discipline

- **Do what was asked.** No unrelated refactors, renames, reformatting or "while I was here" fixes in the same change. Mention them instead.
- **Read before you write.** Read the code you are changing and its callers before editing. Search for an existing helper, component or pattern before adding a new one.
- **Follow the project's conventions** (naming, structure, formatting, test style) even where you would choose differently.
- **No speculative features.** Do not add options, abstractions or extension points that no current requirement needs.
- **Smallest change that solves it.** Prefer the fix in one place over a framework for the general case.
- **Keep changes reviewable.** If a task grows, split it and say what is left.
