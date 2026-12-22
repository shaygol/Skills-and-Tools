# Privacy by design

- **Check privacy claims against the code and the database rules,** not against the privacy text.
- **Test access rules with a second ordinary user and a second admin,** not only the owner account.
- **Never treat a permission error as success.**
- **Where users enter sensitive input, say right there who can see it.** Label demo content as fictional.
- **A public repository runs a leak check:** generic patterns (emails, phone numbers, profile links, home-folder paths) in CI, and private terms from a local file before every push. It scans the git history too, not only the current files, and each hit is judged in context: a public account handle or deliberately exempt public data is not a leak.
- **Database access rules have automated tests** against an emulator and deploy from CI, without stored keys.
