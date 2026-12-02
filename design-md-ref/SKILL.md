---
name: design-md-ref
description: "Curated real-brand DESIGN.md library (Linear, Notion, Apple, Stripe, Cal, Mintlify, etc.) & cross-agent DESIGN.md spec locker. Use for real-app UI refs, brand-inspired directions, or locking an approved mockup into DESIGN.md for agent handoff (หา ref แอปดัง, สไตล์แบบ Linear/Apple/Notion, ล็อค DESIGN.md). Not for custom art direction (frontend-design) or audits."
---

<!-- SKILL-VERSION: 2026.12.02 | name: design-md-ref | canonical: ~/.agents/skills/design-md-ref | bump this date on every edit -->

# Design MD Reference & Spec Bridge

Use this skill for two focused jobs:
1. **Real-Brand Reference Discovery:** Pull concrete tokens, layout discipline, and component grammar from curated production `DESIGN.md` files (derived from `VoltAgent/awesome-design-md`) so UI direction starts from real craft instead of generic AI templates.
2. **Cross-Agent `DESIGN.md` Spec Lock:** Distill an approved mockup or direction into a single project-root `DESIGN.md` that Gemini, Claude, Codex, and `impeccable` all read as the Single Source of Truth.

## Lane Boundaries (Do Not Overlap)

- **`design-md-ref` (this skill):** Brand-anchored UI refs + writing/locking project `DESIGN.md` for multi-agent handoff.
- **`frontend-design`:** Original art direction and anti-AI-slop taste when no external brand should be borrowed (e.g. bespoke math study sites).
- **`ui-ux-pro-max`:** Local searchable DB for domain palettes, charts, icons, GSAP, and stack-specific patterns.
- **`impeccable`:** Hands-on redesign, critique, polish, distill, and `DESIGN.md`-aware craft execution.
- **`web-design-guidelines`:** Post-build code & accessibility audit (`file:line` findings).

## Curated Local Catalog (`references/brands/`)

Read only the 1–2 brand files relevant to the current task — never load all files at once.

| Lane | Brand file | Best fit for |
|---|---|---|
| Operate / Desktop | `references/brands/linear.md` | Dark technical tools, hairline panels, keyboard-first precision |
| Operate / Desktop | `references/brands/notion.md` | Calm light workspace, warm neutrals, docs + structured databases |
| Operate / Desktop | `references/brands/raycast.md` | Compact command/launcher density, crisp dark surfaces & shortcuts |
| Operate / Desktop | `references/brands/stripe.md` | High-trust light SaaS, structured tables, clear data hierarchy |
| Operate / Desktop | `references/brands/figma.md` | Multi-panel tool chrome, dense inspectors, canvas-first desktop UI |
| Operate / Desktop | `references/brands/cal.md` | Scheduling, calendars, timetable & period-swap tools |
| Clean / Mobile | `references/brands/apple.md` | iOS/HIG clarity, inset grouped surfaces, generous breathing room |
| Clean / Mobile | `references/brands/airbnb.md` | Approachable light UI, scannable cards, friendly mobile spacing |
| Clean / Mobile | `references/brands/wise.md` | High-legibility numbers/scores, clear status cues, mobile utility |
| Read / Docs | `references/brands/mintlify.md` | Technical docs, calm sidebar + long-form prose rhythm |
| Read / Docs | `references/brands/claude.md` | Warm editorial reading canvas, comfortable serif/sans long-form |
| Read / Docs | `references/brands/vercel.md` | High-contrast monochrome Swiss grid, sharp typographic scale |
| Read / Docs | `references/brands/supabase.md` | Docs + dashboard hybrid, structured dark surface with crisp accents |

Need a brand outside these 13? Fetch on demand from `VoltAgent/awesome-design-md` (`design-md/<brand>/DESIGN.md`) rather than bloating this folder.

## Workflow 1: Brand-Anchored Direction

1. Identify the surface mode (**Operate**, **Clean/Mobile**, or **Read**) and pick 1–2 matching brand files from the table above.
2. Read the brand file's frontmatter tokens (`colors`, `typography`) plus `## Overview`, `## Layout`, `## Components`, and `## Do's and Don'ts`.
3. **Adapt, never clone blindly:**
   - Borrow structural discipline (surface hierarchy, hairline vs shadow, spacing scale, type contrast, restraint).
   - Replace brand logos, marketing fluff, and off-domain colors/fonts with choices grounded in the user's real product, language (e.g. Thai typography legibility), and target viewport (mobile-first vs desktop-first).
4. Present 2–3 concrete direction options (or build a lightweight HTML mockup) for user approval before writing production code.

## Workflow 2: Lock Approved Direction into `DESIGN.md`

When the user approves a mockup or asks to lock a design spec for another agent (e.g. Claude worker):

1. Write `DESIGN.md` at the **project root** (check first if one exists; update deliberately instead of silently overwriting).
2. Include these compact, enforceable sections:
   - **YAML frontmatter:** `colors` (semantic roles + exact hex), `typography` (families, scale, weights, line-height).
   - **Overview & Target Surface:** Product purpose, primary device (e.g. desktop-first vs iPhone/iPad), and tone.
   - **Layout & Surface Rules:** Grid/container widths, surface hierarchy (canvas vs panel vs hairline), spacing rhythm.
   - **Components & States:** Exact patterns for tables/lists/cards/modals/badges, including empty/pending/error states.
   - **Do's and Don'ts (Anti-Drift Rules):** Explicit bans on generic AI defaults and any incumbent patterns being replaced.
   - **Verification Checklist:** Concrete visual/functional checks for the reviewing agent after implementation.
3. Keep `DESIGN.md` concise and concrete (exact hex/px/rem values, no vague adjectives) so downstream worker agents can execute phase-by-phase without drift or wasted tokens.
