# Runs inside the Colab kernel (colab exec -f) after setup.py. Reads /content/jobs.json
# ([{"id", "pdf", "pages"}]), parses pages through the loopback vLLM server in a fresh
# Python process (the kernel cannot import packages installed after it started), and packs
# /content/out.tgz. One JSON line per page keeps the CLI's no-output timeout from firing.
import subprocess
import sys

WORKER = r'''
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading
import pypdfium2
from nemotron_parse.inference import DocumentParser

jobs = json.loads(Path("/content/jobs.json").read_text())
pins = json.loads(Path("/content/pins.json").read_text())
workers = int(sys.argv[1])
local = threading.local()
lock = threading.Lock()


def parser():
    if not hasattr(local, "p"):
        local.p = DocumentParser(base_url="http://127.0.0.1:8000/v1", model="nemotron-parse").__enter__()
    return local.p


def one(job, number, index):
    with lock:  # pdfium is not thread-safe
        with pypdfium2.PdfDocument(job["pdf"]) as doc:
            image = doc[index].render(scale=200 / 72).to_pil().convert("RGB")
    started = time.monotonic()
    try:
        doc, error = parser().parse(image), None
    except Exception as exc:
        doc, error = {"markdown": "", "blocks": []}, repr(exc)[:500]
    seconds = round(time.monotonic() - started, 2)
    out = Path("/content/out") / job["id"]
    stem = out / f"page-{number:04d}"
    stem.with_suffix(".md").write_text(doc.get("markdown", ""), encoding="utf-8")
    stem.with_suffix(".json").write_text(json.dumps(dict(page=number, seconds=seconds, error=error, pins=pins,
                                                         document=doc), ensure_ascii=False), encoding="utf-8")
    print(json.dumps(dict(doc=job["id"], page=number, seconds=seconds, error=bool(error))), flush=True)


t0 = time.time()
for job in jobs:
    (Path("/content/out") / job["id"]).mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(workers) as pool:
    # "index" = position in the uploaded page-subset PDF; page names keep the source numbers.
    tasks = [(j, n, i) for j in jobs for n, i in zip(j["pages"], j.get("index") or [n - 1 for n in j["pages"]])]
    list(pool.map(lambda a: one(*a), tasks))
print("PARSED", round(time.time() - t0, 1), flush=True)
'''

workers = int(globals().get("WORKERS", 0) or __import__("os").environ.get("OT_WORKERS", "4"))
proc = subprocess.Popen(["python", "-c", WORKER, str(workers)], stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True)
for line in proc.stdout:
    print(line, end="", flush=True)
if proc.wait():
    raise SystemExit("parse worker failed")
subprocess.run("cd /content && tar czf out.tgz out", shell=True, check=True)
print("PACKED", flush=True)
