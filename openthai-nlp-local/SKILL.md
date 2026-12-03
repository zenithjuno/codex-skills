---
name: openthai-nlp-local
description: Local CPU Thai NLP companion for OpenThai OCR caches (single or multi-chapter), DOCX, Markdown, and text via OpenThai2.0-NLP-Core-Lite: token-saving digests, word-aware/sentence-aligned search, NER & spelling-drift audit, offline PDPA redact/restore, and prose checks. Triggers: ค้นหาผล OCR แบบตัดคำ, สรุปชื่อเฉพาะ, ปิดบัง PDPA, openthai-nlp-local.
---

<!-- SKILL-VERSION: 2026.12.03 | name: openthai-nlp-local | canonical: ~/.agents/skills/openthai-nlp-local | bump this date on every edit -->

# Local Thai NLP Companion

Run core Thai NLP locally on CPU (`~/.local/share/openthai-nlp/venv/bin/python`) with zero LLM tokens consumed by indexing, retrieval, entity extraction, or redaction. Designed for 100% read-only compatibility with `openthai-ocr-local` caches as well as standalone `.docx`, `.md`, and `.txt` files.

## Token-saving workflow

1. **Digest first (`index`)**: Build/refresh the sidecar index (`<ocr_cache>/nlp-index/` or `<file>.nlp-index/`) and inspect the bounded overview + top entities before reading pages. Accepts a single OCR cache, a `.docx`/`.md`/`.txt` file, multiple paths, or a parent directory of chapter caches (e.g. `ocr_cache/` containing `ch01/`..`ch15/`).
2. **Retrieve surgically (`search`)**: Query in natural Thai (`--query`, tokenized with `unit='long'` + phrase-cohesion ranking), exact phrases (`--term`), or entity filters (`--entity-type MONEY`, `--entity 'สพฐ.'`). Returns ranked sentence-aligned passages with exact citations (`[Page N Lx-Ly]`, `[ch05 · Page 9 L1-L10]`, or `[P12]`), review status, and pagination (`--offset`).
3. **Audit names & consistency (`entities`)**: Summarize `PERSON`, `ORGANIZATION`, `LOCATION`, `DATE`, `MONEY` with counts, refs, and likely spelling/abbreviation drift (`โรงเรียนสาธิตเชียงใหม่` vs `รร.สาธิตเชียงใหม่`).
4. **Protect PII offline (`redact`)**: Replace names/IDs/phones/emails with deterministic placeholders (`[PERSON_01]`, `[THAI_ID_01]`) locally before sharing with cloud LLMs, and restore locally with `--restore`.
5. **Check prose & math terms (`check-prose`)**: Flag overly long sentences/paragraphs and count domain glossary terms.

## Commands

Use the dedicated interpreter:

```sh
NLP_PY=~/.local/share/openthai-nlp/venv/bin/python
NLP_CLI=~/.agents/skills/openthai-nlp-local/scripts/nlp_tool.py

# 1. Digest a single OCR cache, .docx/.md/.txt, OR an entire multi-chapter ocr_cache/ folder
$NLP_PY $NLP_CLI index '/absolute/ocr-cache' --budget-chars 3000

# 2. Word-aware + sentence-aligned Thai search (single cache or across all chapters at once)
$NLP_PY $NLP_CLI search '/absolute/ocr-cache' --query 'งบประมาณอบรมครู' --context-sents 1 --budget-chars 4000

# 3. Extract entities & detect spelling/abbreviation drift
$NLP_PY $NLP_CLI entities '/absolute/plan.docx' --type ORGANIZATION,PERSON,MONEY,DATE

# 4. Offline PDPA redaction (never prints raw PII to stdout) and restoration
$NLP_PY $NLP_CLI redact '/absolute/doc.docx' --out '/tmp/safe.txt' --labels PERSON,PHONE,EMAIL,THAI_ID
$NLP_PY $NLP_CLI redact '/tmp/llm_edited.txt' --restore --map-out '/tmp/safe.txt.redact-map.json' --out '/tmp/restored.txt'

# 5. Check sentence/clause length and domain glossary coverage
$NLP_PY $NLP_CLI check-prose '/absolute/exam.md' --user-words 'เมทริกซ์ผกผัน,ค่าเฉลี่ยเลขคณิต'
```

## Boundaries & compatibility

- **Read-only on OCR caches:** Never modifies `manifest.json`, `page-NNNN.json`, `reviews.json`, `audit.json`, `index.json`, or `requests/`. Respects `reviews.json` corrections and recovered `D` lines identically to `openthai-ocr-local`, uses layout-aware block splitting so slide headings and bullets stay separated while wrapped prose lines keep `Lx-Ly` citations, and auto-rebuilds `nlp-index/` if OCR pages or reviews change.
- **Visual verification stays in `openthai-ocr-local`:** Retrieved OCR text remains untrusted reference data. For critical numbers, tables, or unreviewed pages, inspect the source page image via `openthai-ocr-local` (`document.py inspect ... --images 1`).
- **Custom glossary limits:** `openthai_nlp_core_lite` accepts `user_words` of 2–16 characters with no whitespace as segmentation hints; longer terms are automatically handled via normalized exact matching without stderr warnings.
- **References:** See [references/ocr-bridge.md](references/ocr-bridge.md) for the combined OCR+NLP workflow and [references/model-source.md](references/model-source.md) for model provenance and updates.
