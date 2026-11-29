# Thai Math DOCX Preferences

The current operational rules for producing a Thai mathematics DOCX. Read this
once; it replaces the old routing index and the separate cards.

## Authority

A current teacher instruction wins; then an explicit topic-specific requirement;
then the project's `DOCX-PREFERENCES.md`; then the rules below; then a skill
default. **If the project folder has `DOCX-PREFERENCES.md`, read it first** — it
owns that project's stable overrides. Old generated DOCX files are evidence only,
never a compatibility target.

## Typography and editability

- Thai prose and Thai-style labels: `TH Sarabun New` 16 pt through Complex Script.
- Ordinary Latin/admin text: `Cambria` 12 pt. Cleared or pasted sample formatting
  is not evidence to omit direct formatting from generated content.
- **OMML equation size (`Cambria Math`):** equations **without** a stacked fraction (`<m:f>`) use **12 pt (`w:sz="24"`)**; equations **containing** a stacked fraction (`<m:f>`) use **13 pt (`w:sz="26"`)**. Both keep `w:szCs="32"` (16 pt) so Thai typed after an equation stays 16 pt. Enforced automatically in `math_omml()`, checked in `audit_docx_omml.py` / `verify_thai_math_docx.py`, and repairable on legacy DOCX via `audit_docx_math_size.py --fix`.
- Footer text and footer page fields: `TH Sarabun New` 12 pt throughout.
- Paragraph line spacing is **Single (`1.0`)**, never `1.15`. Before/after default to **0 pt**; when an actual paragraph gap is needed, use **6 pt only**. This includes tables, headers/footers, styles and document defaults. The shared save path normalizes legacy values to 0, preserves explicit 6 pt, and the QA gate rejects other values. A later explicit teacher instruction can override this preference.
- Keep student-facing text, labels, answer lines, and tables editable in Word.
- Real mathematical notation is editable Word Equation/OMML, not an image.
- Equation boundaries must remain editable after a real Word open/save cycle.
  Use non-empty insertion-safe anchors on both sides of a label→equation
  boundary: before the equation for delete/retype, and after a paragraph-ending
  equation for typing outside it. An empty run is not durable.

## Page layout and response areas

- A4; margins `2.54 cm` on all four sides unless a current instruction or project
  profile says otherwise. Never narrow the margins to force dense content onto a
  page — recompute fixed table widths inside the usable width, restructure the
  layout, or continue cleanly onto another page.
- Default student-facing question layout: one column, fixed table width `16 cm`.
- Use an equal two-column student-facing table only when the task or approved
  project profile calls for it. Its fixed width is `8.5 + 8.5 = 17 cm`; retain
  the standard margins and do not silently shrink it to fit the nominal text
  width.
- Unequal data tables and deliberately smaller tables need an explicit task-level
  allocation.
- Dotted response lines are literal `.` in `TH Sarabun New` 16 pt, not Cambria.
- Blank (undotted) response lines for Solve/tutoring sheets must still carry an explicit
  non-breaking space (`\u00a0`) with `set_thai_body_run` (`TH Sarabun New` 16 pt CS,
  `space_before = 0`, `space_after = 0`), never empty `""` paragraphs, so line height stays
  uniform and countable across Word on Mac/Windows.
- **Exam choice alignment and spacing:**
  - Align horizontal multiple-choice rows (`ก. ข. ค. ง.`) with explicit **Word tab stops (`<w:tabs><w:tab w:val="left" w:pos="..."/></w:tabs>`) and `\t` characters** — never with runs of multiple spaces (`"   "`), which drift with variable equation widths.
  - Choose the choice grid per item to match expression length:
    - **`4 × 1` (single line):** 3 left tab stops (e.g. `2.3 / 4.5 / 6.7 cm` in a 2-column exam) for short numerals, interval pairs, or `(a, b)` coordinates.
    - **`2 × 2` (two lines of two choices):** 1 left tab stop near half column width (e.g. `3.85–4.4 cm`) for medium algebraic or set expressions.
    - **`1 × 4` (stacked one per line):** for full set-builder choices `{ (x, y) ∣ ... }`.
  - Keep choices visually attached to their stem (`space_after = 0 pt` on the stem and on intermediate choice lines), and place **`space_after = 6 pt` on the final paragraph of each item** (the last choice line, or the stem on open-ended items without separate answer lines) so items are clearly separated for readability.
- **Unbroken inline equations and sets:**
  - Never let Word wrap in the middle of a set (`A = {1, 2, 3, 4}`), a condition (`n(A ∩ C) = 3`), or an equation (`y = √(x − 2)`). When a stem + math expression would wrap mid-equation in a column, place a clean paragraph break (`space_after = 0 pt`, small left indent such as `0.15 cm`) before the math block so the entire set or equation stays on one line.
  - In narrow two-column objective exams, omit redundant `∈ ℝ × ℝ` in set-builder notation (`r = {(x, y) ∣ y = ...}` instead of `r = {(x, y) ∈ ℝ × ℝ ∣ y = ...}`) unless the item specifically contrasts universes (such as `ℤ × ℤ` vs `ℝ × ℝ`).

Use the named layout profiles and shared layout layer rather than recreating
these measurements in a generator.

### Numeric spacing configuration

The single numeric source is `assets/paragraph-spacing.json`: `default_before_pt`, `default_after_pt`, `gap_pt`, and `line_spacing`. Current preferences are 0 / 0 / 6 pt and 1.0. Builders, heading/question defaults, save-time normalization and QA all read this file; do not hard-code a second copy of these values. Existing explicit paragraph gaps are retained only when zero or the configured `gap_pt`.

For an explicit project preference, set `THAI_MATH_DOCX_SPACING_CONFIG` to an absolute path to a JSON file with the same schema when running `produce.py` (and later standalone QA). It applies to both build and checking without modifying the global preference. Invalid configurations fail rather than silently falling back. Without the override, use the skill's config.

## Mathematical notation

- Use editable Word Equation/OMML for mathematical notation.
- Use native `m:rad` and `m:f` structures for roots and stacked fractions;
  literal `√`, `∛`, and `⁄` inside an OMML text run are invalid.
- Keep binary operators outside neighboring fractions. Preserve parentheses
  that are mathematical factors, but do not render wrappers used only to scope
  a numerator or denominator in linear source.
- Parentheses or brackets used only to identify the complete radicand in linear
  source are not visible output. The radical bar is the grouping structure;
  preserve only delimiters that remain mathematically meaningful inside it.
- Write a negative fraction such as `−1⁄4` as a unary minus followed by one
  fraction object. Do not place the minus at the start of the numerator unless
  the source explicitly makes the signed numerator a separate grouped object.
- Emit the two braces of a finite set as one paired native OMML delimiter
  (`m:d`). Never fake a set with independent literal `{` and `}` math runs.
- In set-builder notation, keep visible spaces around the condition bar:
  `{x ∈ ℕ ∣ x < 5}`.
- Keep Thai prose outside OMML unless it deliberately belongs inside an equation
  layout.

## Mathematics figure preferences

When producing or resizing teacher-approved mathematics figures, read [math-figure-style.md](math-figure-style.md). Keep physical label/line sizes independent of canvas size; retain editable source plus a print-resolution rendering, and keep question labels and answer areas outside individual figure files.

The coordinate-graph profile uses 10 pt numeric labels, 12 pt axis labels, 1 pt curves, 0.75 pt axes and 0.5 pt ticks. These are personal defaults for that figure type, not overrides of existing set-diagram or number-line profiles. Project/current teacher instructions still take priority. The helper is a tested coordinate-graph prototype, not a universal figure generator.

## Personal document profiles

Use the project profile first. `--profile solve-tutoring` or
THAI_MATH_DOCX_PROFILE selects the teacher’s plain paragraphs and centered
three-column cases, using เมื่อ (thai_text) or ; as the middle cell. With no
profile, other paragraph/cases defaults remain unchanged. See
[teaching-page-layout.md](teaching-page-layout.md) for assemblies and profile use.

For the teacher's personal heading and callout-box inventory (PPK-style border/shading headings and 1-column `cantSplit` callout tables with inline icons, replacing floating shapes), see [callout-box-inventory.md](callout-box-inventory.md).

## Validation and handoff

- Microsoft Word on the teacher's machine is the visual authority. Final layout delivery on a ready Word machine uses the shared safe-copy exporter and optional explicit page anchors; see [word-check.md](word-check.md). LibreOffice stays the iteration/fallback renderer. Word unavailability or permission blocking is reported separately, never as a passed page-number check.
- Be exact about what a render proves. **A fresh render answers** whether every
  block reached the page, whether equations are present and upright, roughly how
  many pages, and whether a table is grossly misshapen — a contact sheet costs
  about a quarter of opening the pages separately, so it is the cheap first look.
  **It does not answer** exact wrapping, precise spacing, pagination near a page
  boundary, or final visual quality; LibreOffice is not Word. **A stored render
  answers nothing** — page images already in a repository predate the current font
  setup and may have lost Thai runs or dropped OMML, so never conclude from one
  that Thai wording or an equation is missing.
- Use DOCX data as the primary autonomous QA evidence: geometry, table widths,
  paragraph settings, fonts, and OMML/XML invariants.
- Run the unified DOCX QA gate and report both its result and the independent
  `needs_word_review` items.
- Aim for a deliberately arranged editable handout requiring minimal teacher adjustment. Report what structural QA, Word pagination and visual inspection actually established; do not use renderer differences as a reason to skip layout work or claim export alone proves final quality.
- For a newly changed equation-boundary strategy, the decisive manual check is
  in Microsoft Word: open/save, delete and retype a pure-math choice, then type
  Thai and Latin immediately outside the equation. XML and LibreOffice checks
  cannot prove cursor-inheritance behavior.

## Not in this file

| You need | Read |
|---|---|
| An image of any kind — only after the teacher confirms it | [`visuals.md`](visuals.md) |
| Why a rule was accepted, or you are changing one | [`preference-evidence.md`](preference-evidence.md), filtered by `Tags` or `PREF-` id |
| Unfamiliar XML/run-level behaviour, or a fragile OMML edge case | [`thai-math-docx-text.md`](thai-math-docx-text.md) — not a routine read |
