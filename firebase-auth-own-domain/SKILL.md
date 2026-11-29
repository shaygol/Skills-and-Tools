---
name: "firebase-auth-own-domain"
description: "Use when Google sign-in (the Firebase Auth popup) should show the app's own domain instead of the project's firebaseapp.com domain on a Vercel-hosted app."
---

# Show your own domain on Firebase Google sign-in (Vercel)

`PROJECT` is the Firebase project id and `DOMAIN` is the app's domain (for example `app.example.com`).

## Code (do it, then open a PR)
1. `vercel.json` rewrites, BEFORE the SPA fallback:
   - `/__/auth/(.*)` -> `https://PROJECT.firebaseapp.com/__/auth/$1`
   - `/__/firebase/init.json` -> `https://PROJECT.firebaseapp.com/__/firebase/init.json`
   - make the fallback skip them: `"/((?!api/|__/).*)"`.
2. `src/firebase.ts`: `authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN?.trim() || firebaseConfig.authDomain` (local dev keeps the default).
3. Document `VITE_FIREBASE_AUTH_DOMAIN` in `.env.example`.
4. `npm run lint`, `npm run build`, `npm test`; a build with the env set must inline the domain.

## Order matters (or sign-in breaks)
1. Add the domain to Firebase Auth Authorized domains. Check it with identitytoolkit v3 `getProjectConfig` and the web apiKey; change it with the Identity Toolkit admin v2 API from a machine that has gcloud signed in, or in the console.
2. The owner adds `https://DOMAIN/__/auth/handler` to the OAuth web client's Authorized redirect URIs (console only, no API).
3. Merge the PR.
4. Set `VITE_FIREBASE_AUTH_DOMAIN=DOMAIN` (Production, plain) in Vercel (Vercel MCP `create_project_env` or the dashboard), and make sure a production build runs AFTER it (Vite inlines it at build time).
5. Verify: `https://DOMAIN/__/auth/handler` returns the Firebase handler page, and the production bundle hash equals a local build with the env set.

Never set the env var before steps 2 and 3, or the next production build breaks Google sign-in.

## What users will see (say this up front)
- Google's account chooser shows only the registrable domain: `app.example.com` appears as `example.com`.
- The app NAME appears only after Brand verification (Branding page: home page and privacy policy links, domain verified in Search Console, a few business days). Until then Google shows the domain.
- Options: keep the domain, verify the brand (free), or buy an own domain.

## Working style
Do every step reachable from here (code, PR, Vercel env, merge, deploy, verification) and leave the owner only the console clicks, with direct links. Don't hand over a full checklist.
