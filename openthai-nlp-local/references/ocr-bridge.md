# OCR + NLP Token-Saving Workflow (`openthai-ocr-local` + `openthai-nlp-local`)

## Why combine them

- `openthai-ocr-local` handles PDF rendering, local CPU OCR, visual page verification, corrections (`reviews.json`), and table/formula Markdown reading.
- `openthai-nlp-local` adds a read-only `nlp-index/` sidecar over the OCR cache so LLMs can query Thai text naturally without guessing literal line-wrapped substrings or ingesting raw 8-line chunks.

## Compatibility guarantees

- `openthai-nlp-local` reads `manifest.json`, `page-NNNN.json`, and `reviews.json` using the exact `digest()`, `current_reviews()`, and `effective_lines()` rules from `openthai-ocr-local/scripts/document.py`.
- Layout-aware block splitting separates slide headings, vertical gaps, and bullets (`–`, `1.`, `๑...`) before sentence splitting while keeping wrapped Thai lines intact with exact `Lx-Ly` citations.
- Multi-chapter collections (a parent directory containing `ch01/`, `ch02/`, ...) can be indexed and searched in one command (`index` / `search` / `entities`), returning `[chXX · Page N Lx-Ly]` citations.
- Any corrections or recovered discarded lines (`D*`) recorded via `openthai-ocr-local` `review` immediately invalidate the NLP fingerprint and trigger an automatic sidecar refresh on the next `index` / `search` / `entities` call.
- `openthai-ocr-local` never reads `nlp-index/` and remains 100% unaffected.

## Recommended 4-step pattern for large Thai PDFs

1. **OCR once (`openthai-ocr-local`)**:
   ```sh
   ~/.local/share/openthai-ocr/venv/bin/python \
     ~/.agents/skills/openthai-ocr-local/scripts/document.py prepare \
     '/abs/book.pdf' --out '/abs/book-cache' --images 0
   ```
2. **Get a bounded digest (`openthai-nlp-local`)**:
   ```sh
   ~/.local/share/openthai-nlp/venv/bin/python \
     ~/.agents/skills/openthai-nlp-local/scripts/nlp_tool.py index \
     '/abs/book-cache' --budget-chars 3000
   ```
3. **Search by Thai concepts or entities (`openthai-nlp-local`)**:
   ```sh
   ~/.local/share/openthai-nlp/venv/bin/python \
     ~/.agents/skills/openthai-nlp-local/scripts/nlp_tool.py search \
     '/abs/book-cache' --query 'งบประมาณโครงการพัฒนาครู' --entity-type MONEY
   ```
4. **Visually verify critical citations (`openthai-ocr-local`)**:
   Use the returned `[Page N Lx-Ly]` citation to inspect the original page image and record review evidence in `openthai-ocr-local`:
   ```sh
   ~/.local/share/openthai-ocr/venv/bin/python \
     ~/.agents/skills/openthai-ocr-local/scripts/document.py inspect \
     '/abs/book-cache' --pages 'N' --images 1
   ```
