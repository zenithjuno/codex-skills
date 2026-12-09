# OpenThai 2.2 Markdown on Colab (very large batches only)

Cloud processing. Use it only when **all** of these hold; otherwise use local `read_markdown.py`:

1. The user asked for Colab for this batch (never a silent fallback when the local engine is slow or broken).
2. Every source is a public document: regulations, manuals, published plans. No names, ID or account numbers, receipts, pupil or staff data. The Colab account is the user's personal Google account, so pass `--confirm-public` only after checking this; when unsure, ask.
3. At least `MIN_PAGES` (300) table/formula pages are selected in one run. Several PDFs share one VM, so the ~8-minute setup is paid once. Below the threshold, the Mac reads ~5–15 s/page and is the right tool.

```sh
PY=~/.local/share/openthai-ocr/markdown/venv/bin/python
$PY /Users/chutpong/.agents/skills/openthai-ocr-local/scripts/read_markdown_colab.py \
  '/abs/a.pdf' '/abs/b.pdf#10-240' --out '/abs/task/new-colab-output' --confirm-public --dry-run
```

Run `--dry-run` first: it prints pages, estimated minutes/CU, the per-run cap and this month's spend, and allocates nothing. Then repeat without `--dry-run`. `--smoke-test` (≤5 pages) is only for verifying the tool after a change.

## Guards built into the helper

- Refuses without `--confirm-public`, below 300 pages, when the estimate exceeds the per-run cap, or when it would pass the monthly cap. Caps live in `~/.local/share/openthai-ocr/colab/limits.json` (`monthly_cu`, `per_run_cu`); only the user changes them.
- Uploads PDFs straight to the VM (`colab upload`), never to Drive. Does not mount Drive.
- Uploads only the selected pages (a page-subset PDF made before the VM exists), with 3 tries per file; page names keep the source numbering. A 24 MB book needed for 4 pages timed out as a whole upload (9 Dec 2026).
- The parse runs detached on the VM and the helper polls `colab_vm/status.py` every minute, so a dropped Wi-Fi link costs a retry, not the work (9 Dec 2026: a DNS outage at page 317/440 killed a streamed exec and 0.85 CU). 15 failed polls in a row, a dead worker or the wall-clock limit stop the run.
- Stops the VM in `finally`, also on error, timeout, SIGTERM or SIGHUP, retrying `sessions`/`stop` for up to 15 minutes through network outages, then confirms with `colab sessions`. A wall-clock limit (pages × 9 s + 15 min) kills a stuck parse. If the run prints `WARNING: stop failed`, run `colab stop --all` immediately and check `colab usage`.
- Appends every run (including failures and smoke tests) to `~/.local/share/openthai-ocr/colab/ledger.jsonl` with balance before/after. `colab-run.log` in the output keeps CLI output with runtime tokens redacted.
- L4 capacity is sometimes briefly unavailable (HTTP 503, no charge): allocation retries 3 times, 90 s apart, then fails cleanly. After any failure the helper asks the server which VMs exist and stops this run's VM if it is listed.
- If a local step fails after the download (unpacking, checks), resume with `read_markdown_colab.py --finalize OUT`. The GPU work is in `OUT/out.tgz`; do not pay for a new VM.
- Login is the user's: if `colab usage` would prompt, the helper stops and says so. The user runs `colab usage` once in Terminal.app. Never run `colab drivemount`, `auth`, `repl` or bare `ssh`.

## Output

`OUT/run.json` (sources with SHA-256 and pages, plan, CU before/after/spent, minutes, session) and one folder per source `OUT/NN-name/page-NNNN.md/.json`, the same format as `read_markdown.py`. Page JSON `pins` names the model revision, vLLM version and GPU, which is how the error ledger separates engines. The helper finishes by running `check_markdown.py check OUT`. Continue with [markdown-review.md](markdown-review.md).

## Measured (8 Dec 2026, one 127-page public OBEC guideline)

L4 at 2.73 CU/hour; setup 7 min; 4.4 s/page one at a time (the helper sends 4 pages at once by default); 127 pages for 0.64 CU including setup. End-to-end smoke test of this helper (3 pages, 4 workers): 10 minutes, 0.19 CU, VM confirmed stopped; checks re-found the same table errors. Accuracy was **not** better than local 2.1. Each version made different table errors (2.2 dropped two values beside a merged cell on one page; 2.1 produced narrower header spans on others). The speed is the only gain. Every result still goes through the checks.

Pins: model `iapp/OpenThai2.2-OCR-Markdown-20261127` revision `5218d5b17b49f07422d548703ccb77d2f06c76a3`, `vllm==0.32.0`, default MTP draft (DFlash2 not used). Update only by the model-source procedure, then re-run a smoke test and a known-table comparison.
