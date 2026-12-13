# thai-math-docx — shared API cheat-sheet

The inventory of what the skill already centralizes. **Read this before writing
any generator; open script sources only when it is insufficient.** Never
hand-roll a helper listed here — the audit fails a generator that reimplements it.
**Maintenance:** a commit that adds/renames a public function updates this too.

New generator: copy `assets/generator-template.py`. Import from each heading's
module. Sizes pt; margins/gaps twips; `_cm` widths take cm, else EMUs.

## builder — `thai_math_docx_builder` (document, runs, tables, math)
- `new_document()` / `configure_document(doc)` — start; apply Thai/Latin defaults
- `enforce_document_font_defaults(doc)` — docDefaults survive Clear Formatting
- `add_heading(doc, text, space_after=…)`
- `add_paragraph(doc, parts=…, space_after=…)` — parts = list of part-dicts
- `add_question_block(doc, number, prompt_parts, space_after=…)`
- `add_table(doc, rows, widths=…, layout_profile=…)` — rows = cells of parts
- `append_parts(paragraph, parts)` / `append_math(paragraph, expr)`
- `math_omml(expr)` — expr-dict/list/str → OMML string
- `set_thai_body_run(run, bold=…, size=…)` / `set_thai_label_run(…)`
- `set_table_fixed_widths(table, widths)` — EMUs
- `standard_activity_table_widths(column_count)` / `current_student_table_widths(layout)`
- `normalize_document_spacing(doc)` — body/tables/headers/styles: enforce the active numeric spacing config
- `save_docx(doc, path)` — normalizes paragraph spacing, writes + runs Thai-font normalization
- `normalize_docx_theme_thai_fonts(path, target_font=…)` — standalone re-normalize

## layout — `thai_math_docx_layout` (cells, columns, response lines)
- `set_cell_margins(cell, top, start, bottom, end)` — twips, keyword-only
- `set_cell_borders(cell, **edges)` / `clear_cell_borders(cell, edges=…)`
- `set_cell_shading(cell, fill, pattern=…, color=…)`
- `set_repeat_table_header(row, repeat=…)`
- `equal_widths_cm(total_width_cm, column_count)` → widths for…
- `set_table_fixed_widths_cm(table, widths_cm)` — cm variant
- `apply_student_table_width_profile(table, layout)` — the approved student widths
- `set_section_columns(section, count, gap_twips, separator=…)`
- `apply_section_profile(section, profile)` / `add_section_transition(document, profile, start=…)`
- `add_dotted_response_lines(container, count=…, dots=…, space_after_pt=…, line_spacing=…)`
- `get_current_layout_profile(use_case)` — named profile

## patterns — `thai_math_docx_patterns` (reusable blocks)
- `add_synthetic_division(container, root=…, coefficients=…, products=…, results=…, total_width_cm=…, root_width_cm=…, border_size=…)` — editable traditional synthetic-division layout; `products` omits the empty brought-down slot
- `add_question_grid(document, questions, columns=…, cell_margins_twips=…)`
- `add_worked_example(document, title, prompt_parts, steps, heading_fill=…)`
- `add_response_area(container, label=…, line_count=…, dots=…)`
- `add_svg_picture(container, source_path, width_cm=…, alt_text=…)` — native embedded SVG package part
- `add_media_block(container, block, expert_extension=…)`
- `add_styled_heading(container, text_or_parts, *, kind="section_heading" | "sub_heading" | "exercise_banner", page_break_before=…, keep_next=…, icon=…)` — border+shading heading (no floating shape; `exercise_banner` includes inline pencil icon by default)
- `add_callout_box(container, kind, title, body_paragraphs, *, total_width_cm=…, icon=True, space_after_pt=6.0)` — 1-column callout box (`definition`, `theorem`, `property` = 2-row header-band; `caution`, `funfact`, `note`, `strategy` = 1-row left-accent) with bundled inline icons (`assets/icons/`), `cantSplit`, editable OMML, and a default 6 pt spacer paragraph so consecutive boxes never auto-merge in Word; presets in `HEADING_PRESETS` / `CALLOUT_PRESETS`

## recipes — `thai_math_docx_recipes` (whole-document assembly)
- `build_handout(title, introduction_parts, worked_examples, practice_questions, practice_columns=…)`
- `build_exam_paper(title, instruction_parts, objective_questions, written_questions, objective_columns=…)`
- `build_answer_key(title, answers)`

## expr — `thai_math_expr` (math shorthand; never hand-roll these)
- `expr(parts)` · `paren(parts, beg=…, end=…)` · `frac(num, den)` · `sup(base, exponent)` — accept scalar/dict/list

## adapter — `thai_math_source_adapter` (normalize external data → parts)
- `normalize_parts(parts)` / `validate_parts(parts)` / `as_items(value)`
- `normalize_math_string(value)` — string → math item list

## part `type` (append_parts / add_paragraph)
`plain` `text` `thai_text` `latin_text` `upright` `math` `frac` `sup` `sub_sup`
`nary` `integral` `lim` `lim_low` `binom` `matrix` `cases` `table` `set_expr`
`set_card` `logic_imp` `logic_iff` `logic_equiv_expr`

## expr `kind` (inside a `math`/`expr` fragment)
`expr` `plain` `text` `thai_text` `latin_text` `upright` `neg` `frac` `sup` `sub`
`sub_sup` `rad` `bar` `acc` `nary` `integral` `lim` `lim_low` `log` `func` `binom`
`matrix` `cases` `label` `line_break`

## figure style — math_figure_style (opt-in coordinate-graph prototype)
- PrintStyle.load(height_cm, view_height=760, path=…) · .token(name) · .units(pt) · .points(units) · .raster_scale — preserve physical print styles; see math-figure-style.md
- verify_docx_media(docx_path, image_paths, height_cm) — check final embedded image heights, order and hashes; does not replace unified DOCX QA

## preferences — `thai_math_docx_preferences`
- `load_spacing_preferences(path=None)` — validated spacing JSON; defaults to assets/paragraph-spacing.json, with optional THAI_MATH_DOCX_SPACING_CONFIG project override; used by builder and QA

## Word / personal-profile tooling (CLI, not generator helpers)
- `produce.py --word-check [--page-plan plan.json] [--profile solve-tutoring]`
- `word_export_pdf.py IN.docx OUT.pdf [--json]` — shared copy-only Word exporter
- `word_page_check.py WORD.pdf --plan plan.json` — unique explicit page anchors
- `audit_docx_math_size.py FILE.docx [--fix (-i | --output OUT.docx)]` — audit or normalize OMML sizes (fraction `<m:f>` = 13 pt / `sz=26`, non-fraction = 12 pt / `sz=24`)
