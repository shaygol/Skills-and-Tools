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
