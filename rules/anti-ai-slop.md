# Anti-AI-Slop & Engineering Guidelines

## 1. Anti-AI-Slop Policy (Zero Tolerance)

All documentation, README files, docstrings, and commit messages must adhere to high-signal, sober engineering prose. Strictly avoid common AI generation artifacts:

- **No Emoji Salad:** Do not add emojis to Markdown headings (`#`, `##`, `###`) or bullet points (e.g. avoid `🚀`, `📌`, `🎓`, `💡`, `✨`, `🔥`). Keep headings clean, sober, and professional.
- **No Fluff or Melodramatic Intros:** Avoid generic conversational filler and LLM tropes such as:
  - *"Modern computing systems face an unprecedented shift..."*
  - *"In today's fast-paced digital landscape..."*
  - *"This repository serves as a testament / open hub..."*
  - *"Delve into"*, *"embark on a journey"*, *"seamless synergy"*, *"game-changing"*.
  State technical facts, design choices, formulas, and measured outcomes directly.
- **No Vanity Badges:** Never add decorative badges that link to `#`. Only include functional badges that reflect real project state (e.g., runtime version, test status, license).
- **No Pompous Meta-Commentary or Corporate Apologetics:** Do not write defensive disclaimers explaining that an AI helped or framing notes with inflated corporate jargon. Keep guides concise and action-oriented.

---

## 2. Communication & Language

- **User Communication:** Match the user's language (in Hebrew, use clear RTL formatting when rendering HTML).
- **Repository Artifacts:** Write codebase files, unit tests, technical documentation, and Git commit messages in **clear, idiomatic English** unless a file or project is explicitly designated in another language.

---

## 3. Technical Rigor

- **Sparring Partner Method:** Use AI as an intellectual sparring partner to challenge reasoning, not as an oracle for unverified answers.
- **Ground Truth Priority:** If an AI assertion disagrees with a published paper, specification, or measured output, **the specification/code always wins**.
- **Link Integrity:** Verify that all internal markdown links (relative file paths, image embeds, and URL-encoded filenames) resolve cleanly.
- **Test-Driven Verification:** Any modification to core logic, generators, or metrics must maintain 100% test pass rates.
- **Proportional Feedback Triage:** Treat single-user (N=1) feedback as a signal to log, not a mandate for sweeping redesigns. Ship low-risk fixes for clear blockers first, and wait for repeated signal before broad typography or layout overhauls.
- **Check What Already Exists First:** Before proposing or building any new UI surface, menu, or modal, inventory what already exists in the codebase (including behind buttons and dialogs)—visual review alone misses existing surfaces.
- **Visual & Cross-Page UI Verification:** When fixing a layout or wrapping snag (e.g., `text-balance` on desktop or oversized mobile buttons), scan sibling views for the same pattern and verify visual proportions on real viewports—not just `scrollWidth <= innerWidth`.
- **Verify Against Code, Rules, and Real Output:** Check privacy/security claims against actual code and database rules (not copy), verify bundle/perf assumptions with measurements, and verify final output on the real target surface/device before calling it ready.
- **Deterministic Logic in Code, Not Prompts:** Scores, verdicts, quotas, and billing must be computed in tested code; LLMs only supply evidence or prose.
- **Production Error Hygiene:** Never render raw `error.message` or stack traces to end users in production error boundaries; log to console only and auto-recover once from stale lazy-loaded chunks after deploys.
- **Never Silently Revert Approved Decisions:** Reviews and follow-up passes may suggest changes, but never silently undo wording or product decisions the owner already approved.
- **Consult the Shared Playbook:** Before starting a new project, major architecture change, or launch prep, read the relevant sections of `add-project-lessons/playbook.md`.
