# Pre-launch checklist

Each item is a yes/no check. Copy it into the project and tick it before launch.

## Experience

- [ ] Light and dark mode checked, and the check really ran in the mode it claims
- [ ] No personal names or emails in public content
- [ ] Accessibility: contrast, keyboard, ARIA

## Privacy and security

- [ ] Everything the privacy text promises is enforced in the database rules and server code
- [ ] A second user and a second admin were tested against every rule
- [ ] Secrets only in environment variables
- [ ] Security headers and CORS checked; development parameters do not reach production

## Infrastructure

- [ ] Database rules deploy automatically and are tested
- [ ] Backups enabled, with periodic restore drills
- [ ] CI is green
- [ ] Domain, sitemap, canonical and robots are correct
- [ ] Error and usage monitoring, with a daily report
- [ ] A performance budget runs in CI
- [ ] Old branches deleted, docs in sync

## Marketing

- [ ] Share image and OG tags, a "how it works" page, privacy, terms and accessibility statement
- [ ] A generic contact address
