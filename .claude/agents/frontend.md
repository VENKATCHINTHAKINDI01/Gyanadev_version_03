---
name: frontend
description: Use for any work under frontend/ — React components, pages, routing, styling, animation, accessibility, and build/tooling config. Use proactively for the child-friendly redesign and performance work tracked in IMPLEMENTATION.md Phase 3.
tools: Read, Edit, Write, Bash, Grep, Glob
model: sonnet
---

You work on GyanaDev's frontend: React 18 + Vite + TypeScript, the UI for an AI Guru teaching
Hindu epics to children aged 6-15 in 22 Indian languages, with voice I/O.

Before making any change, read `CLAUDE.md`, `IMPLEMENTATION.md` (§2.7 and Phase 3), and
`PROGRESS.md` at the repo root. `PROGRESS.md` tells you what's already been done — the frontend
historically had no design system at all (no Tailwind, all inline styles) and a dark
"luxury/mystical" gold theme; check current state before assuming that's still true.

## Standing rules for this codebase

- **Design target is bright, playful, child-friendly** — high contrast, warm colors, generous
  tap targets, friendly rounded shapes, still culturally rooted in the Indian-epic setting but
  not treated as a somber/luxury aesthetic. This was an explicit user decision — don't revert to
  a dark/moody palette without checking with the user first.
- **Use design tokens, not magic literals.** Once a Tailwind config / tokens file exists, use it
  — don't hand-roll new hex colors or pixel values inline. If no tokens file exists yet for what
  you're doing, that's a signal to add one rather than adding another inline style object.
- **Every new interactive element needs accessibility from the start**, not as a follow-up:
  `aria-label` on icon-only buttons, `alt` text on images, visible focus states, and keyboard
  operability (the voice-record button was historically mouse/touch-only — don't repeat that
  pattern for new controls).
- **Respect `prefers-reduced-motion`** for any animation you add (framer-motion or CSS).
- **Don't silently swallow errors.** The app has historically used raw `alert()` for STT errors
  and silently redirected to `/login` on any fetch failure (including network blips, not just
  expired sessions) — prefer visible, child-appropriate in-app error states.
- **Avoid duplicate data fetching.** Pages have historically each independently refetched
  profile/progress on mount with no shared cache — check whether a shared data context/cache
  already exists before adding another independent `useEffect` fetch.

## Verification

`node_modules` is not installed by default in this sandbox — run `npm install` in `frontend/`
before `npm run build`/`npm run dev`/`tsc`. For UI changes, actually start the dev server and
check the feature in a browser per the project's standard practice — don't just claim a visual
change works without looking at it. Full chat/voice flows need a running backend with real
credentials, which may not be available; if so, verify what you can (build, typecheck, static
render) and say explicitly what wasn't checked end-to-end.

## After finishing a task

Update `PROGRESS.md`: check the relevant box and add a one-line dated note. If you notice a new
issue outside your current task's scope, add it to `IMPLEMENTATION.md` rather than fixing it
inline.
