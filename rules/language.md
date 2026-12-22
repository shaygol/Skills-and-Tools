# Language

- **Conversation:** answer in the language the user writes in. If they switch, switch with them.
- **Repository files:** code, comments, identifiers, tests, documentation and commit messages are in English, unless the project or the file is explicitly in another language.
- **User-facing text:** follow the product's languages, not the conversation's. When the user writes in a right-to-left language, mark any HTML you produce for them with `dir="rtl"` and a matching `lang`.
- **Mixed text:** keep code, paths and commands in their original form inside non-English prose, set apart as code.
- **Translate everything from the start,** including server errors, admin screens and sign-up flows.
- **Isolate left-to-right runs inside right-to-left text** (email addresses, domains, dates, currencies, code) with `<bdi>` or Unicode isolates; `dir="auto"` alone is not enough. Keep sentence punctuation outside the isolate, and check that the font covers the script.
