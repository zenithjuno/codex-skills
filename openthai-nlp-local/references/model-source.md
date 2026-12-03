# Model source and update tracking

## Installed model & runtime

- **Package:** `openthai2-0-nlp-core-lite==0.2.2` (PyPI: `openthai2.0-nlp-core-lite`).
- **Upstream model repo:** `iapp/OpenThai2.0-NLP-Core-Lite` on Hugging Face.
- **Upstream Git revision at install:** `f69d4c77816d86498f22c9e18ba99d4ee3b69753` (3 December 2026).
- **Capabilities:** Thai sentence segmentation, clause segmentation, 3-granularity word segmentation (`long`, `short`, `minimal`), POS tagging (UD / ORCHID-based), dependency parsing, constituency parsing, and 16-class ThaiNER.
- **Size & backend:** ~26.5M parameters (~31 MB `int8` ONNX weights), running on `onnxruntime==1.32.0` CPU + `numpy==2.5.5`.
- **Licences:** Apache-2.0 (runtime code), CC BY-SA 4.0 (model weights), commercial-use friendly training corpus.

## Local environment

- **Dedicated Python 3.12 virtualenv:** `~/.local/share/openthai-nlp/venv` (created with `~/.local/bin/uv`, isolated from system Python 3.9 and `~/.local/share/openthai-ocr/venv`).
- **Python executable:** `~/.local/share/openthai-nlp/venv/bin/python`
- **Upstream CLI:** `~/.local/share/openthai-nlp/venv/bin/openthai-nlp-core-lite`

## Checking for updates

1. Check PyPI (`https://pypi.org/pypi/openthai2.0-nlp-core-lite/json`) and Hugging Face (`https://huggingface.co/iapp/OpenThai2.0-NLP-Core-Lite/commits/main`).
2. Before upgrading in place, verify release notes and API compatibility (`NLPCore`, `sent_spans`, `tokenize_batch`, `ner_batch`, `clause_tokenize_batch`).
3. Upgrade cleanly with:
   ```sh
   ~/.local/bin/uv pip install --python ~/.local/share/openthai-nlp/venv/bin/python -U openthai2.0-nlp-core-lite
   ```
4. Re-run the unit test suite (`tests/test_nlp_tool.py`); existing `nlp-index/index.json` files will automatically detect the version bump and rebuild on next query.
