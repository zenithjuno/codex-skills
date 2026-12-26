---
name: distill
description: >-
  User-invoked learning ceremony (/distill or /distill <focus>). Distills
  pivotal fixes and breakthroughs from the session, explains why they mattered
  so the user learns too, and proposes updates to rules, skills, or memory.
  Proposes only; edits nothing until approved.
disable-model-invocation: true
---
<!-- SKILL-VERSION: 2026.12.26 | name: distill | canonical: ~/.agents/skills/distill | bump this date on every edit -->

# Distill

Run a deliberate **two-way learning ceremony** at the end of a task or after a
meaningful turning point. Unlike `/retro` (which audits agent environment
friction and prunes dead tooling) and `feedback-to-leverage` (automatic
mid-task safeguards), `/distill` captures **reusable knowledge and judgment**:
what flipped the outcome, *why* it mattered so the user learns too, and where
the lesson belongs.

Do not write, edit, or delete any file until the user approves the proposal.

## 1. Scope the Session (Dual Mode)

- **Targeted (`/distill <focus>`)**: Focus directly on the lesson, convention,
  or pattern the user named. Verify it against what actually happened in this
  session before proposing.
- **Reflective (`/distill` bare)**: Review the current session for pivotal
  moments:
  - Explicit corrections that changed direction ("no", "instead", "that broke")
  - Failed attempt -> working fix transitions (isolate the exact pivot)
  - Breakthroughs or unexpectedly effective prompts, patterns, or workflows
    worth repeating
  - Existing rules or skills that missed an edge case or gave outdated guidance
- **No-op exit**: If nothing reusable or insightful emerged (pure one-off
  preference or routine work), say so plainly and stop. Never invent a rule
  just to produce output.

## 2. Inspect Existing Surfaces First (Update-First)

Before proposing a new file, inspect existing knowledge files in the workspace
and user config so proposals match local conventions and **update existing
rules or skills** rather than creating duplicates:

- Project rules: `CLAUDE.md`, `.claude/rules/*.md`, `AGENTS.md`, `GEMINI.md`,
  `.agents/rules/*.md`
- Skills: `.claude/skills/`, `.agents/skills/`, `~/.agents/skills/`
- Claude auto-memory (if present for this project): `MEMORY.md`

## 3. Classify Each Candidate (Narrowest Surface Wins)

Every candidate must trace to a concrete moment from Step 1. Pick the narrowest
effective home (prefer higher rows when multiple fit):

| Signal / Lesson Type | Best Surface |
| :--- | :--- |
| Existing rule or skill missed an edge case or is outdated | **Update** that existing file first |
| Invariant tied to specific file types or directories | **Scoped rule** (`.claude/rules/<topic>.md` with `paths: [...]`, or `.agents/rules/<topic>.md` with `trigger: glob`) |
| Multi-step procedure, flag recipe, or repeatable checklist | **Skill** (`.claude/skills/<name>/SKILL.md` or `~/.agents/skills/<name>/SKILL.md`) |
| Short, high-signal invariant needed almost every turn | **Always-on rule** (`CLAUDE.md` / `~/.claude/CLAUDE.md` under ~200 lines; or `AGENTS.md` in non-Claude repos) |
| Personal workflow habit that should not clutter repo `CLAUDE.md` | **Auto Memory** (`MEMORY.md`, Claude Code) |
| Mental model, prompting insight, or trade-off valuable to the human, not worth encoding as agent prose | **Human takeaway only** (no file edit) |
| Pure tool/environment friction, repeated expensive calls, dead-weight pruning, or regression needing a test/lint/script | **Route to `/retro` or code safeguard** (do not paper over with prose) |

Choose **workspace** vs. **global** scope based on whether the lesson is
repo-specific or applies across projects.

## 4. Present the Proposal (Mandatory Gate)

Respond in the user's language. Order candidates by impact (highest first) and
keep each item sharp and concrete — no generic advice. Format each candidate as:

```text
### <N>. <Short title>

- **Pivot (Before -> After):** <concrete moment: what failed, drifted, or unlocked the win>
- **Why it mattered (Takeaway):** <underlying lever or reason — what made the outcome good or bad so you can reuse this judgment>
- **Action & Target:** <Update / Create / Human takeaway only / Route to /retro> — `<exact path>` (<workspace / global>)
- **Why this surface:** <1 line: why here instead of a broader or narrower surface>

<Exact diff or verbatim content block to add/change; omit for Human takeaway only or Route to /retro>
```

End with a brief prompt asking which numbers to apply, adjust, or skip — then
**stop and wait**.

## 5. Apply Only What Is Approved

After explicit approval:
1. Apply only the approved candidates (incorporating any user wording or scope
   edits).
2. Validate written files:
   - `.claude/rules/*.md` uses a valid YAML `paths:` list when path-scoped.
   - `.agents/rules/*.md` uses a valid YAML `trigger:` (`always_on`,
     `model_decision`, `glob`, or `manual`).
   - `SKILL.md` has valid `name` and `description` frontmatter.
3. If an approved change edits or creates a skill under `~/.agents/skills/`,
   follow `skill-release` (preflight -> audit -> release) so symlinks and the
   Git mirror stay in sync.
4. Report the exact files changed (or skipped) concisely.
