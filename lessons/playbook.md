# Lessons playbook

Generic lessons from real projects, written so they apply to any app. Each lesson is a rule, then the failure that taught it. "Seen in" counts the projects where it came up; a lesson seen in more projects carries more weight.

No project, client or product names, no people, no URLs to private systems, no secrets. Project-specific notes stay with the project. To add lessons, use the [add-project-lessons](../add-project-lessons/) skill.

Last updated: 2026-11-29.

## Product and UX

1. **Fit every screen to the user's state.** Guest, signed in, zero balance, group member, host, admin. Walk through the app as each one. Why: payment buttons showed no price or balance, and the home page did not say where the user was. Seen in: 1.
2. **Always show where the user is.** An active menu item, breadcrumbs where useful, and no screen that shows the same information twice. Seen in: 1.
3. **No business values in code.** Prices, quotas, expiry and spend caps are admin settings, each with a default and the current real value next to it. Seen in: 1.
4. **i18n from day one,** including server errors, admin screens and join flows. Test right-to-left with mixed text: a monospace font may lack the script, `dir=auto` is not enough, and addresses and dates break without bidi isolation. Seen in: 1.
5. **Check privacy against the code and the database rules, not against the wording.** Why: a review of the privacy text missed that admins could read user content; only reading the rules showed it. Seen in: 1.
6. **Empty, error and loading states are screens.** Each says what to do next. Seen in: 1.
7. **Keep pricing to one number.** One balance, always visible. Why: a daily quota next to a credit balance confused users. Seen in: 1.
8. **Guests:** save on the device, move the data to the account on sign-in, a shared daily cap, and fail closed when the cap service is down. Seen in: 1.
9. **A system, not patches.** UI fixes go through the shared parts (page shell, button, chip, design tokens). A fix on one page creates the next exception and sometimes a regression. Why: four small PRs fixed symptoms; one of them caused horizontal overflow at 768px and clipping at 320px. The root cause was that language, theme and header were set in five places and the primary button in seven. Seen in: 1.
10. **No horizontal scroll on mobile.** Controls shrink with the width (short label, a "more" menu). Every tap target is at least 44px and no text is under 12px. Seen in: 1.
11. **Every menu item has a full label and a short label** in one structure, so narrow screens do not need special cases. Seen in: 1.
12. **Check what already exists first.** Before designing any UI, list every surface in the code that does the same job, including what sits behind buttons: modals, popovers, dropdowns. The design doc records it, and the approver asks "what already exists?" before signing. Why: a second settings menu was nearly built while a settings modal already held account, language and theme. Three AI reviewers and a coordinator missed it because they all reviewed screenshots. A visual review answers "how does it look", not "what is already there". Seen in: 1.

## Engineering and operations

1. **Logic that must be consistent lives in tested code, not in a prompt.** Scores, verdicts and billing are decided in code; the model only brings evidence. Why: the model invented numbers and ignored prompt rules. Seen in: 1.
2. **Database permission rules have emulator tests and deploy from CI,** without stored keys. Seen in: 1.
3. **Serverless functions keep no state in memory.** Rate limits, quotas and cleanup use timestamps in a durable store. Paid calls take an idempotency key and a cache, and refund on failure. Why: an in-memory rate limiter, timer-based cleanup, and dropped mobile responses that were retried caused double charges. Seen in: 1.
4. **Never swallow permission errors as success,** and never throw inside a realtime listener callback. Test secondary admins against every rule. Seen in: 1.
5. **Admin numbers need ordered queries.** A `limit(N)` without an order gives misleading totals. Seen in: 1.
6. **Treat code synced from another tool as a regression risk.** Before merging it, check the build, the preview deploy, and whether removed code came back. Seen in: 1.
7. **Review in stages, then verify.** Architect, developer and QA passes, then a round that re-checks each finding. P0 before launch, P1 before load. Why: this found four launch blockers that single reviews missed. Seen in: 1.
8. **Test a prompt against the real model before saying it works,** and write down what was not tested. Seen in: 1.
9. **Update the architecture docs with every new data collection or model change.** Seen in: 1.
10. **Screenshot gate before merging UI.** A matrix of 320/360/768/1280px × each language × guest and signed in, with before and after, best as a Playwright test in CI: no horizontal overflow, nothing clipped, an account control on every page. Seen in: 1.
11. **Structural changes get a reviewed design doc before code,** and are measured before deciding. Seen in: 1.
12. **Check assumptions about the code with data.** Why: "information pages do not load the backend SDK" was false; a bundle measurement showed the text pages loading the whole app. Seen in: 1.
13. **Performance budget in CI.** Lazy loading, splitting or a new dependency can make the site several times slower without any test failing. A Playwright test on slow 4G with CPU throttling measures bytes and time for each main route and for a cached menu click, and fails over budget. Bytes are the hard gate (stable); time is a wide ceiling. Also check that pages that do not need the backend SDK do not download it. Why: a text page grew to 2 MB and 11 seconds on a slow phone, and every menu click became a full page load. Only the product owner noticed. Seen in: 1.
14. **Split the bundle and prefetch in the background.** Replace `window.confirm` with an in-app dialog. Seen in: 1.
15. **A public repository gets a leak check.** Generic patterns (emails, phone numbers, profile links, home-folder paths) run in CI; names and other private terms come from a local file outside the repository and run before every push. Seen in: 1.

## Working with AI agents

1. **Split the roles.** One model plans and decides, a cheaper one supervises, another does routine work and reviews. Fixes go back to the reviewer for a second opinion, up to two rounds. Seen in: 1.
2. **Agents can stop silently.** If an agent is asked for a status every few minutes, a missed status is a failure: check it and restart it. Seen in: 1.
3. **Fewer approval prompts, not fewer safeguards.** Allow routine commands, deny dangerous ones, and ask only for permission or IAM changes. Seen in: 1.
4. **Before and after screenshots for every UI change.** Seen in: 1.
5. **Long jobs on a small home server** run from a queue, one at a time, and survive a reboot. Give the board a proper power supply. Seen in: 1.
6. **Never revert what the owner already approved.** A review suggests changes; it does not silently undo approved wording or decisions. Seen in: 1.
7. **Verify the final output where the user will use it** (the real file, on the real device) before calling it ready. Seen in: 1.

## Pre-launch checklist

Each item is a yes/no check.

### Product and experience

- [ ] Every screen checked as a new guest, a guest with saved work, signed in, zero balance, group member, host and admin
- [ ] Empty, error and loading states explain what happened and offer a next step
- [ ] Screenshot matrix 320/360/768/1280px × each language × guest and signed in: no horizontal overflow, nothing clipped, before and after
- [ ] Light and dark mode checked, and the check really ran in the mode it claims
- [ ] Every page shows an account control and an active menu item, and every menu item leads somewhere
- [ ] Headings, buttons and chips come from shared components (no ad-hoc heights or text under 12px outside them)
- [ ] For each new component or screen, an inventory of what already exists (including modals, popovers and dropdowns) is in the design doc
- [ ] No personal names or emails in public content
- [ ] Accessibility: contrast, keyboard, aria

### Privacy and security

- [ ] Everything the privacy text promises nobody can see is enforced in the database rules and server code
- [ ] A secondary user and a secondary admin were tested against every rule
- [ ] Secrets only in environment variables, never in chat or code
- [ ] Security headers and CORS checked; dev parameters do not reach production

### Money and load

- [ ] Global, guest, user and group spend caps are configurable
- [ ] Rate limits and quotas do not depend on process memory
- [ ] A retry never charges twice; a failure refunds
- [ ] No hard-coded business values

### Infrastructure

- [ ] Database rules deploy automatically and are tested
- [ ] CI is green, emulator tests run
- [ ] Domain, Google sign-in (authorized domain, redirect), sitemap, canonical and robots are correct
- [ ] One real test against the production model with real input
- [ ] Error and usage monitoring, with a daily report
- [ ] Performance budget runs in CI: bytes and time on slow mobile for the main routes and a cached menu click
- [ ] Old branches deleted, docs in sync

### Marketing

- [ ] Share image and OG tags, a "how it works" page, privacy, terms, accessibility statement
- [ ] A generic contact address
- [ ] A first paying customer before building payments
