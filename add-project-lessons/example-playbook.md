# Lessons playbook (example)

An example of the format the add-project-lessons skill reads and writes. Your own playbook lives outside this repository; see [README.md](README.md).

Sample entries that show the format; the "Why:" lines are illustrative. In a real playbook each lesson is a rule written to apply to any app, then the failure that taught it. "Seen in" counts the projects where it came up; a lesson seen in more projects carries more weight.

No project, client or product names, no people, no URLs to private systems, no secrets.

Last updated: YYYY-MM-DD.

## Product and UX

1. **Empty, error and loading states are screens.** Each says what happened and what to do next. Why: a blank list after a failed fetch looked like "you have no data", and users started over. Seen in: 1.

## Engineering and operations

1. **Serverless functions keep no state in memory.** Rate limits and quotas use timestamps in a durable store. Why: an in-memory counter reset on every cold start, so the limit never applied. Seen in: 1.
2. **Never write to one output file from concurrent processes.** Give each worker its own output and merge afterwards. Why: parallel writes to one JSON file interleaved and corrupted it. Seen in: 1.

## Working with AI agents

1. **Verify the final output where the user will use it** (the real file, on the real device) before calling it ready. Why: a document that passed every check rendered with broken fonts in the viewer the user actually opened. Seen in: 1.

## Pre-launch checklist

Each item is a yes/no check.

### Product and experience

- [ ] Empty, error and loading states explain what happened and offer a next step

### Privacy and security

- [ ] Secrets only in environment variables, never in chat or code
