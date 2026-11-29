# Model source and update tracking

## Installed model

- **Model:** `iapp/OpenThai2.2-OCR-Text-20261127` (OpenThai 2.2 OCR Text).
- **Publisher:** iApp Technology / OpenThai.
- **Model-card version:** v2.2.1, 27 November 2026.
- **Installed upstream Git revision:** `81237a7e44cee9588ca31bea0f0abdf0653adcb1`.
- **Recorded installation date:** 29 November 2026.
- **Task:** Thai and English printed-text OCR on CPU. Returns reading-order text plus line boxes and confidence; no reconstructed table grid. Auto-rotates sideways/upside-down pages and deskews slanted scans; optional `--dewarp` flattens curved/tilted phone photos.
- **Detector:** PaddlePaddle PP-OCRv6-tiny, `det.onnx`, 1,780,590 bytes.
- **Recognizer:** iApp Thai CTC line recognizer fine-tuned from PP-OCRv6-tiny, `rec.onnx`, 2,392,837 bytes.
- **Second recognizer:** `rec2.onnx`, 2,392,837 bytes, for selective re-reading of loopless Thai fonts.
- **Thai-numeral ๙ classifier (2.2.1):** `judge9.onnx`, 1,689,357 bytes (422K params), reduces old-style `๙` misread as `๕`. Core OCR ONNX files total about 8.3 MB.
- **Optional phone-photo dewarper (2.2.0, `--dewarp`):** `dewarp/dewarp_mask.onnx`, 4,611,287 bytes (from OpenThai 2.2.1) plus `dewarp/inference.onnx`, 31,684,150 bytes (`PaddlePaddle/UVDoc_onnx`, Apache-2.0, revision `3bcf535371727d11e783101f79a504c68848aae3`, LFS SHA-256 `54cab30dc2cf347b4f3d6971c833b1c3d84f5ef17280f1f6d15796bff20e63d6`).
- **Licence:** Apache-2.0, upstream `NOTICE` retained in the installed model folder.
- **Backend used here:** ONNX Runtime, explicitly `CPUExecutionProvider`; no GPU or hosted OCR API.

These facts describe the installed release, not whichever release is newest when this reference is read. Read `models/REVISION` in the installation for the actual local pin.

## Canonical upstream links

- [Model card and usage](https://huggingface.co/iapp/OpenThai2.2-OCR-Text-20261127)
- [Current source and model files](https://huggingface.co/iapp/OpenThai2.2-OCR-Text-20261127/tree/main)
- [Upstream commit history — check here for updates](https://huggingface.co/iapp/OpenThai2.2-OCR-Text-20261127/commits/main)
- [Exact installed source revision](https://huggingface.co/iapp/OpenThai2.2-OCR-Text-20261127/tree/81237a7e44cee9588ca31bea0f0abdf0653adcb1)
- [Optional UVDoc dewarper, exact revision](https://huggingface.co/PaddlePaddle/UVDoc_onnx/tree/3bcf535371727d11e783101f79a504c68848aae3)
- [Publisher's Thai installation guide](https://iapp.co.th/blog/openthai2p0-ocr-how-to-run)
- [Publisher's English installation guide](https://iapp.co.th/en/blog/openthai2p0-ocr-how-to-run)

The related [OpenThai2.2-OCR-Markdown-20261127](https://huggingface.co/iapp/OpenThai2.2-OCR-Markdown-20261127) is a **different model**, derived from NVIDIA Nemotron 3.5 Parse, with a different licence and runtime. It is installed separately (using the official 2.1 GGUF until upstream publishes a 2.2 GGUF) for selected pages. See [Markdown usage and installed sources](markdown.md).

## Local resources

Runtime root: `~/.local/share/openthai-ocr/`.

- `venv/bin/python`: dedicated Python environment; `requirements-lock.txt` records installed package versions.
- `models/REVISION`: installed upstream commit pin.
- `models/det.onnx`, `rec.onnx`, `rec2.onnx`, `judge9.onnx`, `rec_dict.txt`, `det.yml`, `config.json`: inference resources.
- `models/dewarp/dewarp_mask.onnx`, `models/dewarp/inference.onnx`, `models/dewarp/UVDOC_REVISION`: optional UVDoc phone-photo dewarper (`--dewarp`).
- `models/runtime/__init__.py`, `line_engine.py`, `thai_norm.py`, `dewarp.py`: upstream Python runtime code, downloaded from the same revision as the weights.
- `models/README.md`, `NOTICE`, `SHA256SUMS`: upstream documentation and checksum reference.

The skill release intentionally excludes model weights, the Python environment, and user documents. Another machine needs a separate runtime installation. Use the publisher's installation guide and the exact source revision above for reproducibility; on Apple silicon use ONNX Runtime CPU as this helper does.

## Checking and applying an update

1. Read the current local `models/REVISION`; compare it with upstream Hugging Face tags, commit history and iApp release notes. The skill’s GitHub repository tracks our wrapper and instructions. The weights and upstream runtime are released on Hugging Face. Resolve the desired release tag to an immutable commit before downloading. A changed commit may be documentation only, not new weights.
2. When an update is requested, review runtime/API changes, dependencies and licence. Download a complete candidate into a separate model directory from **one exact commit**, retaining the old installation. Do not mix runtime code and weights from different revisions.
3. Verify relevant downloaded model/runtime files against upstream checksums where provided. In v2.2.1 (`81237a7e44ce`), all 14 downloaded model, config, notice and runtime files matched `SHA256SUMS`; `README.md` was updated in the release commit without regenerating `SHA256SUMS` (actual SHA-256 `ff69afe6fbb58e7a4f03b05cdb6e69ddc241957a8a9dfef676c24e58bac64e2c`). If no trustworthy matching manifest is available, record actual SHA-256 hashes and the immutable source URLs instead of claiming upstream checksum verification.
4. Before replacing the active model, test representative readable Thai page images and a multi-page scan. Visually confirm Thai glyphs exist in the input first. Compare text, important numbers, runtime, and memory with the previous version; include known OCR mistakes. High line confidence alone does not prove correct transcription.
5. If the update passes, install the complete model directory and update `models/REVISION` to the exact commit. Update this reference when its installed-model facts change, refresh the dependency lock if dependencies changed, validate the skill and release the scoped changes.
6. Use a fresh output cache for the new revision. The helper includes the revision in its cache identity and rejects a cache created with a different model revision. Preserve old outputs for comparison.

Do not automatically replace the working model merely because upstream changed. A request to check for updates is read-only; an explicit update/install request authorizes the corresponding local change.

On the M5 Mac with 24 GB unified memory, use Text for batch search and prose. Consider Markdown GGUF with the publisher’s llama.cpp fork and Metal for selected table/formula pages after testing against originals. The skill disables Text v2.1.4 automatic decimal-comma rewriting to preserve evidence for auditing.
