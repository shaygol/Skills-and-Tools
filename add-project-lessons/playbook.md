# Lessons playbook

Generic lessons from real projects, written so they apply to any app. Each lesson is a rule, then the failure that taught it. "Seen in" counts the projects where it came up; a lesson seen in more projects carries more weight.

No project, client or product names, no people, no URLs to private systems, no secrets. Project-specific notes stay with the project. To add lessons, use the add-project-lessons skill ([SKILL.md](SKILL.md), in this folder).

Last updated: 2026-12-02.

## Product and UX

1. **Fit every screen to the user's state.** Guest, signed in, zero balance, group member, host, admin. Walk through the app as each one, and hide account-level controls from guests. Why: payment buttons showed no price or balance, the home page did not say where the user was, and showing global settings controls to first-time guests cluttered the hero. Seen in: 2.
2. **Always show where the user is.** An active menu item, breadcrumbs where useful, and no screen that shows the same information twice. Seen in: 1.
3. **No business values in code.** Prices, quotas, expiry and spend caps are admin settings, each with a default and the current real value next to it. Seen in: 1.
4. **i18n from day one,** including server errors, admin screens and join flows. Test right-to-left with mixed text: a monospace font may lack the script, `dir=auto` is not enough, and addresses and dates break without bidi isolation. Seen in: 1.
5. **Check privacy against the code and the database rules, not against the wording.** Why: a review of the privacy text missed that admins could read user content; only reading the rules showed it. Seen in: 2.
6. **Empty, error and loading states are screens.** Each says what to do next. Seen in: 1.
7. **Keep pricing to one number.** One balance, always visible. Why: a daily quota next to a credit balance confused users. Seen in: 1.
8. **Guests:** save on the device, move the data to the account on sign-in, a shared daily cap, and fail closed when the cap service is down. Seen in: 1.
9. **A system, not patches.** UI fixes go through the shared parts (page shell, button, chip, design tokens). A fix on one page creates the next exception and sometimes a regression. Why: four small PRs fixed symptoms; one of them caused horizontal overflow at 768px and clipping at 320px. The root cause was that language, theme and header were set in five places and the primary button in seven. Seen in: 1.
10. **No horizontal scroll on mobile.** Controls shrink with the width (short label, a "more" menu). Every tap target is at least 44px and no text is under 12px. Seen in: 1.
11. **Every menu item has a full label and a short label** in one structure, so narrow screens do not need special cases. Seen in: 1.
12. **Check what already exists first.** Before designing any UI, list every surface in the code that does the same job, including what sits behind buttons: modals, popovers, dropdowns. The design doc records it, and the approver asks "what already exists?" before signing. Why: a second settings menu was nearly built while a settings modal already held account, language and theme. Three AI reviewers and a coordinator missed it because they all reviewed screenshots. A visual review answers "how does it look", not "what is already there". Seen in: 1.
13. **State privacy and ownership prominently where users enter sensitive input, and label demo examples unmistakably as fictional.** Why: visitors seeing sample entries on a landing page assumed submitted content was public and shared, creating a trust blocker until privacy reassurance was placed on the home hero and input modal and examples were labeled as demo-only. Seen in: 1.
14. **Treat single-person feedback as a signal to log, not a mandate to redesign.** Separate zero-downside fixes for clear blockers from broad typography or layout overhauls until multiple users repeat the same issue. Why: one busy tester's quick skim suggested resizing fonts across the app, while the high-signal blocker was privacy clarity. Seen in: 1.

## Engineering and operations

1. **Logic that must be consistent lives in tested code, not in a prompt.** Scores, verdicts and billing are decided in code; the model only brings evidence. Why: the model invented numbers and ignored prompt rules. Seen in: 1.
2. **Database permission rules have emulator tests and deploy from CI,** without stored keys. Seen in: 1.
3. **Serverless functions keep no state in memory.** Rate limits, quotas and cleanup use timestamps in a durable store. Paid calls take an idempotency key and a cache, and refund on failure. Why: an in-memory rate limiter, timer-based cleanup, and dropped mobile responses that were retried caused double charges. Seen in: 1.
4. **Never swallow permission errors as success,** and never throw inside a realtime listener callback. Test secondary admins against every rule. Seen in: 1.
5. **Admin numbers need ordered queries and clear time scopes.** A `limit(N)` without an order gives misleading totals, and mixing today, 30-day, and all-time metrics without labels makes daily monitoring harder. Seen in: 2.
6. **Treat code synced from another tool as a regression risk.** Before merging it, check the build, the preview deploy, and whether removed code came back. Seen in: 1.
7. **Review in stages, then verify.** Architect, developer and QA passes, then a round that re-checks each finding. P0 before launch, P1 before load. Why: this found four launch blockers that single reviews missed. Seen in: 1.
8. **Test a prompt against the real model before saying it works,** and write down what was not tested. Seen in: 1.
9. **Update the architecture docs with every new data collection or model change.** Seen in: 1.
10. **Screenshot gate before merging UI.** A matrix of 320/360/768/1280px × each language × guest and signed in, with before and after, best as a Playwright test in CI: no horizontal overflow, nothing clipped, an account control on every page. Automated overflow checks alone miss layout proportions such as stretched full-width mobile buttons or unnecessary desktop heading wraps caused by `text-balance` inside narrow containers. Seen in: 2.
11. **Structural changes get a reviewed design doc before code,** and are measured before deciding. Seen in: 1.
12. **Check assumptions about the code with data.** Why: "information pages do not load the backend SDK" was false; a bundle measurement showed the text pages loading the whole app. Seen in: 1.
13. **Performance budget in CI.** Lazy loading, splitting or a new dependency can make the site several times slower without any test failing. A Playwright test on slow 4G with CPU throttling measures bytes and time for each main route and for a cached menu click, and fails over budget. Bytes are the hard gate (stable); time is a wide ceiling. Also check that pages that do not need the backend SDK do not download it. Why: a text page grew to 2 MB and 11 seconds on a slow phone, and every menu click became a full page load. Only the product owner noticed. Seen in: 1.
14. **Split the bundle and prefetch in the background.** Replace `window.confirm` with an in-app dialog. Seen in: 1.
15. **A public repository gets a leak check.** Generic patterns (emails, phone numbers, profile links, home-folder paths) run in CI; names and other private terms come from a local file outside the repository and run before every push. Seen in: 2.
16. **Omit `Cross-Origin-Opener-Policy` when using popup OAuth, and keep popup sign-in over redirect in normal browsers.** OAuth providers send COOP headers on the popup that emit harmless `window.closed` / `window.close` console warnings; setting COOP on the host breaks popup auth, while switching to redirect drops unsaved in-memory UI state. Why: a one-off popup-blocked error alongside COOP console warnings looked like a broken host header, though the host intentionally omitted COOP. Seen in: 1.
17. **Exclude admin and dev traffic from product usage metrics, but keep it in real AI spend.** Mark admin browsers locally for visit counters and tag admin API calls on the server so user, project, and call-count metrics reflect real customers without hiding actual model bills. Why: testing on production inflated daily visits and check counts, making real adoption hard to read. Seen in: 1.
18. **Keep database and auth SDK imports out of UI components and contexts, with zero runtime overhead.** Route all client subscriptions and queries through service modules and server stores behind interfaces. Why: direct SDK calls inside components and contexts scatter database coupling; moving them to services adds zero latency while preparing for a future backend swap. Seen in: 1.
19. **Run CI stages in parallel with browser caching and dynamic test discovery.** Split unit tests, database emulator tests, and browser E2E tests into parallel jobs, cache the browser binary, and discover test files dynamically. Why: running everything sequentially and re-downloading the browser on every run made CI slow even when unit tests took only seconds. Seen in: 1.
20. **Enforce CSP and HSTS early, and pair `npm audit --omit=dev --audit-level=critical` with Dependabot.** Report-only CSP does not block attacks, and `npm audit` on devDependencies can break CI on transitive CLI advisories that never ship to production. Why: running `npm audit --audit-level=high` across all packages failed CI on a transitive dev-emulator dependency. Seen in: 1.
21. **Pair 7-day PITR with weekly (not daily) scheduled backups for early-stage databases.** Point-in-time recovery already covers minute-by-minute restores for the last week, so daily snapshots duplicate storage cost. Why: daily backups alongside PITR added unnecessary backup volume for a low-traffic database. Seen in: 1.
22. **Avoid reserved keywords like `click` as Mermaid `classDef` names.** GitHub's Mermaid renderer parses `click` as a link/callback directive and fails to render the diagram. Why: `classDef click ...` caused a parse error on the README pipeline diagram. Seen in: 1.
23. **Update static route-guard tests when splitting server route modules.** Regex checks that scan only the main server file break or miss routes once endpoints move into separate files. Why: extracting routes into a module caused the static POST-route guard test to fail with a lower route count. Seen in: 1.
24. **Check application logs when a config or plugin fails to load silently, and avoid unexpanded `~` paths or filesystem junctions in external manifests.** Why: Windows directory junctions were skipped by the discovery scanner, and `~/` in a JSON config failed absolute-path resolution in the app log until replaced with a full path. Seen in: 1.
25. **Never write to a shared output file from concurrent processes.** Give each parallel worker or scraper its own output directory and merge deduplicated records before the next stage. Why: concurrent writes to one JSONL file risk interleaved lines, whereas separate outputs merge cleanly without race conditions. Seen in: 1.
26. **Verify external or AI-suggested endpoints, identifiers, and addresses live before importing them into a catalog.** External suggestions often guess slugs, mix up providers, or cite stale or non-existent channels and moved offices. Why: unverified suggestions produced 404 endpoints, wrong provider labels, and dead or months-stale feeds until checked against live responses. Seen in: 1.
27. **Filter on listing summaries before fetching expensive per-item detail pages.** When a search endpoint returns summary cards and full details require one request per item, drop irrelevant or already-covered items (such as entries already pulled from a primary API) on the card first. Why: fetching every detail page wasted most requests and triggered rate limits (`HTTP 429`). Seen in: 1.
28. **Keep test config and fixture files out of directory-scanning data folders.** Place temporary configs in a parent directory or under a non-matching extension so loaders that scan a folder for data files do not ingest them. Why: a temporary `.md` config placed inside the test output folder was read as a data record by the directory loader. Seen in: 1.
29. **Auto-recover from stale lazy-loaded chunks after deploys, and never display raw `error.message` to end users in production.** Detect dynamic-import and chunk-load failures in the error boundary, trigger a single guarded reload (plus a cache-busting recovery button), and keep raw error details in the console only. Why: back-to-back deploys left open mobile tabs requesting replaced chunk hashes, trapping users on an error screen whose plain home link did not recover until chunk auto-reload was added. Seen in: 1.

## Working with AI agents

1. **Split the roles.** One model plans and decides, a cheaper one supervises, another does routine work and reviews. Fixes go back to the reviewer for a second opinion, up to two rounds. Seen in: 1.
2. **Agents can stop silently.** If an agent is asked for a status every few minutes, a missed status is a failure: check it and restart it. Seen in: 1.
3. **Fewer approval prompts, not fewer safeguards.** Allow routine commands, deny dangerous ones, and ask only for permission or IAM changes. Seen in: 1.
4. **Before and after screenshots for every UI change.** Seen in: 1.
5. **Long jobs on a small home server** run from a queue, one at a time, and survive a reboot. Give the board a proper power supply. Seen in: 1.
6. **Never revert what the owner already approved.** A review suggests changes; it does not silently undo approved wording or decisions. Seen in: 1.
7. **Verify the final output where the user will use it** (the real file, on the real device) before calling it ready. Seen in: 2.
8. **Default to parallel subagents for independent batches (discovery, intake, ranking, and per-item builds), followed by a single merge and consistency pass.** Why: running 100+ items sequentially in one context was slow; splitting into parallel batches cut turnaround while keeping verdicts comparable in one final pass. Seen in: 1.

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
- [ ] Database PITR and scheduled backups enabled, with periodic restore drills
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
