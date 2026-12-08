# Checking Markdown tables and keeping an error ledger

Applies to any Markdown output folder: local `read_markdown.py` or `read_markdown_colab.py`. Use the Markdown interpreter `~/.local/share/openthai-ocr/markdown/venv/bin/python` and `scripts/check_markdown.py`. A Colab run folder (with `run.json`) expands to its per-document folders automatically.

## 1. Automatic leads: `check`

```sh
check_markdown.py check '/abs/output' [--text-cache '/abs/document.py-cache']
```

Writes `checks.json` and a short `checks.md` per folder and prints the most suspicious pages. These are leads for visual checking, not a verdict, and an unflagged page is not proven correct.

- **Grid overflow:** a row carries text beyond the table's usual width. Typical cause is a wrong `rowspan` that pushes values into a new column.
- **Short header:** a heading row (rows 1–3) is narrower than the body. Typical cause is a wrong `colspan`.
- **Numbers missing / extra:** compared with an independent reference. Missing numbers are judged against the body text (top/bottom 7% excluded); extra numbers are judged against the whole page. The reference is the PDF text layer if the page has one. Otherwise pass `--text-cache` with a `document.py prepare` cache of the same PDF, which uses the separate CTC Text OCR. Only grouped, decimal or 3+ digit numbers raise a flag. Small list markers go into `*_minor`.
- **`no_number_reference`:** the page has no text layer and no Text cache was given, so numbers on it are unchecked.

Measured on the 127-page pilot: 28 pages flagged, including every table error found by hand.

## 2. Look, then record: `record`

Open the source page image (`document.py crop`, or render the page) and compare the flagged table. Record only what you actually compared:

```sh
# a value the model got wrong or dropped (cell = row/column after span expansion)
check_markdown.py record '/abs/output/NN-doc' --page 113 --table 1 --cell R31C6 --before '' --after '340' \
  --verdict corrected --type missing_value --evidence 'row 31 vs source image' --checker 'Claude (Opus)'
# the structure is wrong: give the whole corrected table as CSV
check_markdown.py record ... --table 1 --table-csv '/abs/fixed.csv' --verdict corrected --type span_wrong --evidence '...' --checker '...'
# a table checked and found right: give how many cells were compared (the denominator for error rates)
check_markdown.py record ... --table 1 --verdict matched --checked-cells 40 --evidence '...' --checker '...'
```

- `--before` must equal the cell's current text (Thai digits normalised), so the record cannot land on the wrong cell. For row/column positions, print the grid with `markdown_tables.grids` and `grid_rows`.
- Error types: `missing_value`, `wrong_value`, `extra_value`, `span_wrong`, `row_missing`, `row_or_column_shift`, `header_wrong`, `text_wrong`, `other`.
- `uncertain` keeps an unresolved reading visible. Never turn it into `corrected` without evidence. `--checker` names who looked (a person or a model), never a guess.
- Each record stores the page's Markdown SHA-256 and engine pin. If the page is regenerated, its old records become stale and stop applying.

Records are appended to `reviews-markdown.jsonl` in that folder and to the central ledger `~/.local/share/openthai-ocr/markdown-reviews-ledger.jsonl` (append-only, local only). Raw `page-NNNN.md` files are never edited.

## 3. Use the result: `export` and `stats`

```sh
check_markdown.py export '/abs/output'      # tables/page-NNNN-tK.csv + tables/index.json
check_markdown.py stats                      # central ledger; or pass folders
```

`export` writes every table as CSV with Arabic digits, applying cell corrections, or a structural CSV in place of the model grid. `index.json` gives each table's status: `unreviewed`, `reviewed`, `cells_corrected`, `structure_corrected`, with `+uncertain` and `+grid_inconsistent` suffixes and a `stale_reviews` count. Use only `reviewed`/`corrected` tables for figures that matter. Arithmetic checks (row/column totals) belong to the task's own Python on these CSVs.

`stats` counts verdicts, error types and checked cells per engine. Over time this shows where each model version fails, for example merged cells next to "not funded" spans, and whether an upgrade helped.
