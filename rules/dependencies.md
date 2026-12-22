# Dependencies

- **Prefer what is already there:** the standard library, then dependencies the project already uses. A new package needs a reason a few lines of code would not cover.
- **Check before adding:** maintenance activity, known vulnerabilities, license compatibility and size.
- **Use the project's package manager** and update its lock file in the same change.
- **No silent upgrades.** Major-version bumps and upgrades unrelated to the task are separate changes.
- **Verify the API against the installed version,** from its docs or source, not from memory.
- **Audit what ships:** run the vulnerability audit on production dependencies (for example `npm audit --omit=dev`) and keep automated dependency updates on, so dev-only advisories do not block CI.
