# Git hygiene

- **Branch and pull request.** Do not push to the default branch. One topic per branch.
- **Commit only when asked,** and only the files that belong to the change. Review `git status` and the diff before committing.
- **No secrets or personal data.** Never commit `.env` files, keys, tokens, credentials or local settings. If one was committed, rotate it; deleting the file does not remove it from history.
- **Commit messages:** an imperative subject line under about 72 characters, then a body that says why when the diff does not make it obvious.
- **No destructive shortcuts.** No force-push to shared branches, no `reset --hard` over uncommitted work, no skipped hooks or signing, unless the user asked for it.
- **Fix the cause of a failing hook or check,** rather than bypassing it.
