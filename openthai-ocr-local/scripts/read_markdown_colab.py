#!/usr/bin/env python3
"""OpenThai 2.2 Markdown on a rented Colab GPU, for very large batches only.

Cloud processing, never a silent fallback: the user must have asked for Colab, the
documents must be public (the Colab account is the user's personal Google account),
and the batch must reach MIN_PAGES selected pages. Files are uploaded straight to the
VM, never to Drive; the VM is always stopped, even on error or timeout. Output matches
read_markdown.py (page-NNNN.md/.json per document folder) and is checked afterwards
with check_markdown.py.

Sources: PDF paths, optionally with pages as PATH#1-20,30. Several PDFs share one VM
(the ~8-minute setup is paid once), which is how a batch reaches the threshold.
If a local step fails after download, `read_markdown_colab.py --finalize OUT` resumes
without a new VM.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time

HERE = Path(__file__).resolve().parent
STATE = Path.home() / '.local/share/openthai-ocr/colab'
MIN_PAGES = 300          # below this, read_markdown.py on the Mac is the right tool
SMOKE_MAX_PAGES = 5      # --smoke-test: verify the tool after a change, nothing else
RATE = {'L4': 2.73}      # CU/hour measured 8 Dec 2026; the live rate is re-read after allocation
SETUP_MINUTES = 8        # pip + model download + vLLM start, measured 7 min
SECONDS_PER_PAGE = 4.5   # one-at-a-time median on L4; workers only make it faster
DEFAULT_LIMITS = dict(monthly_cu=20, per_run_cu=5)


def redact(text):
    """Drop short-lived runtime proxy tokens from logs and errors."""
    return re.sub(r'(token=)[\w.\-]+', r'\1<redacted>', text or '')


def pages_from(spec, total):
    if not spec:
        return list(range(1, total + 1))
    pages = []
    for part in spec.split(','):
        a, _, b = part.strip().partition('-')
        first, last = int(a), int(b or a)
        if not 1 <= first <= last <= total:
            raise ValueError(f'Page range {part} is outside 1-{total}')
        pages += range(first, last + 1)
    return sorted(set(pages))


def resolve(sources):
    import pypdfium2

    docs = []
    for i, item in enumerate(sources, 1):
        path, _, spec = item.partition('#')
        path = Path(path).expanduser().resolve(strict=True)
        if path.suffix.lower() != '.pdf':
            raise ValueError(f'{path.name}: only PDF sources are supported')
        with pypdfium2.PdfDocument(str(path)) as doc:
            total = len(doc)
        safe = re.sub(r'[^\w\-ก-๙]+', '-', path.stem).strip('-')[:60] or 'doc'
        docs.append(dict(id=f'{i:02d}', folder=f'{i:02d}-{safe}', path=str(path),
                         sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                         pages=pages_from(spec, total), total_pages=total))
    return docs


def subset_pdf(src, pages, dest):
    """Copy only the selected pages into a small PDF: uploads stay short even when a
    24 MB book is needed for 4 pages. Page names keep the source numbering (jobs.json)."""
    import pypdfium2
    with pypdfium2.PdfDocument(src) as doc:
        small = pypdfium2.PdfDocument.new()
        small.import_pages(doc, [n - 1 for n in pages])
        small.save(dest)
        small.close()


def wait_for_parse(colab, session, pages, log, poll=60, max_misses=15):
    """Poll the detached parse on the VM. A failed poll (e.g. the user's Wi-Fi dropping)
    only costs a retry: the VM keeps working, unlike a streamed exec that dies with the link."""
    deadline, misses = time.time() + pages * SECONDS_PER_PAGE * 2 + 900, 0
    while True:
        time.sleep(poll)
        try:
            text = colab('exec', '-s', session, '--timeout', '60', '-f', str(HERE / 'colab_vm/status.py'),
                         timeout=180)
            state = json.loads([line for line in text.splitlines() if line.startswith('{')][-1])
        except Exception as exc:
            misses += 1
            print(f'status check failed ({misses}): {str(exc)[-120:]}; the VM keeps parsing', flush=True)
            if misses >= max_misses:  # a long outage or a broken status script: stop paying
                raise RuntimeError(f'{misses} status checks failed in a row; stopping the VM')
        else:
            misses = 0
            log.write(f'status {json.dumps(state, ensure_ascii=False)}\n')
            log.flush()
            print(f"parsed {state['pages']}/{pages} pages", flush=True)
            if state['failed']:
                raise RuntimeError(f"parse failed on the VM: {state['tail']}")
            if state['packed']:
                return state
        if time.time() > deadline:
            raise RuntimeError('parse exceeded its wall-clock limit; stopped')


def stop_session(colab, session, log, tries=30, pause=30):
    """Stop this run's VM and confirm the server no longer lists it; retry through network
    outages for up to tries x pause seconds. Returns True only once confirmed."""
    for attempt in range(1, tries + 1):
        try:
            listed = colab('sessions', timeout=120, log=log)
            if session not in listed:
                return True
            colab('stop', '-s', session, timeout=300, log=log)
        except Exception as exc:
            print(f'stop/confirm attempt {attempt} failed: {str(exc)[-120:]}', flush=True)
        time.sleep(pause)
    return False


def estimate(pages, gpu):
    minutes = SETUP_MINUTES + pages * SECONDS_PER_PAGE / 60
    return round(minutes, 1), round(minutes / 60 * RATE[gpu], 2)


def limits():
    path = STATE / 'limits.json'
    if not path.is_file():
        STATE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_LIMITS, indent=1))
    return {**DEFAULT_LIMITS, **json.loads(path.read_text())}


def spent_this_month():
    path, month, total = STATE / 'ledger.jsonl', datetime.date.today().strftime('%Y-%m'), 0.0
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                if row.get('started', '').startswith(month):
                    spent = row.get('cu_spent')
                    total += spent if spent is not None else row.get('cu_estimate', 0)
    return round(total, 2)


class Colab:
    def __init__(self, config):
        exe = shutil.which('colab') or str(Path.home() / '.local/bin/colab')
        if not Path(exe).exists():
            raise SystemExit('colab CLI not installed: uv tool install google-colab-cli')
        self.base = [exe, '--config', str(config)]

    def __call__(self, *args, timeout=600, log=None):
        done = subprocess.run(self.base + list(args), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=timeout)
        if log:
            log.write(redact(f'$ colab {" ".join(args)}\n{done.stdout}{done.stderr}\n'))
            log.flush()
        if done.returncode:
            raise RuntimeError(f'colab {args[0]} failed: {redact((done.stderr or done.stdout).strip())[-400:]}')
        return done.stdout + done.stderr

    def stream(self, *args, timeout, log):
        """Run with live output to the log; kill after `timeout` seconds of wall time."""
        log.write(f'$ colab {" ".join(args)}\n')
        proc = subprocess.Popen(self.base + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        deadline = time.time() + timeout
        for line in proc.stdout:
            log.write(redact(line))
            log.flush()
            if time.time() > deadline:
                proc.kill()
                raise RuntimeError(f'colab {args[0]} exceeded {timeout}s; stopped')
        if proc.wait():
            raise RuntimeError(f'colab {args[0]} failed; see colab-run.log')

    def balance(self, log=None):
        text = self('usage', timeout=90, log=log)
        bal = re.search(r'balance:\s*([\d.]+)', text)
        rate = re.search(r'rate:\s*([\d.]+)', text)
        return float(bal[1]) if bal else None, float(rate[1]) if rate else None


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--finalize':
        return finalize(Path(sys.argv[2]).expanduser().resolve())
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('sources', nargs='+', help='PDF or PDF#pages')
    cli.add_argument('--out', type=Path, required=True, help='New output folder')
    cli.add_argument('--confirm-public', action='store_true',
                     help='Required: every source is a public document without personal data')
    cli.add_argument('--gpu', choices=sorted(RATE), default='L4')
    cli.add_argument('--workers', type=int, default=4, help='Pages in flight on the GPU')
    cli.add_argument('--max-cu', type=float, help='Refuse if the estimate is higher (default: limits.json per_run_cu)')
    cli.add_argument('--dry-run', action='store_true', help='Print the estimate and stop; no VM')
    cli.add_argument('--smoke-test', action='store_true',
                     help=f'Verify the tool after a change: at most {SMOKE_MAX_PAGES} pages, below MIN_PAGES')
    args = cli.parse_args()

    if not args.confirm_public:
        cli.error('Colab runs on a personal Google account: pass --confirm-public only for public documents '
                  'without names, IDs, account numbers or receipts. Otherwise use read_markdown.py locally.')
    docs = resolve(args.sources)
    pages = sum(len(d['pages']) for d in docs)
    if args.smoke_test:
        if pages > SMOKE_MAX_PAGES:
            cli.error(f'--smoke-test takes at most {SMOKE_MAX_PAGES} pages')
    elif pages < MIN_PAGES:
        cli.error(f'{pages} pages selected; Colab is only for batches of at least {MIN_PAGES} pages. '
                  'Use read_markdown.py on this Mac.')
    lim = limits()
    minutes, cu = estimate(pages, args.gpu)
    cap = args.max_cu if args.max_cu is not None else lim['per_run_cu']
    month = spent_this_month()
    plan = dict(pages=pages, documents=len(docs), gpu=args.gpu, est_minutes=minutes, est_cu=cu,
                per_run_cap=cap, spent_this_month=month, monthly_cap=lim['monthly_cu'])
    print(json.dumps(plan, ensure_ascii=False), flush=True)
    if cu > cap:
        cli.error(f'Estimate {cu} CU exceeds the per-run cap {cap}; split the batch or ask the user')
    if month + cu > lim['monthly_cu']:
        cli.error(f'Estimate would pass the monthly cap ({month}+{cu} > {lim["monthly_cu"]} CU); ask the user')
    if args.dry_run:
        return

    out = args.out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=False)
    log = (out / 'colab-run.log').open('w', encoding='utf-8')
    colab = Colab(out / 'colab-sessions.json')
    session = 'otmd-' + time.strftime('%m%d%H%M%S')
    started = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    run = dict(started=started, session=session, sources=docs, smoke_test=args.smoke_test, plan=plan,
               workers=args.workers)

    def terminate(signum, frame):
        raise SystemExit(f'signal {signum}')

    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGHUP, terminate)
    try:
        before, _ = colab.balance(log)
    except subprocess.TimeoutExpired:
        raise SystemExit('colab is waiting for a login: the user runs `colab usage` once in Terminal.app')
    run['cu_before'] = before
    upload = out / 'upload'  # page subsets, made before a VM exists so local work costs no CU
    upload.mkdir()
    for d in docs:
        subset_pdf(d['path'], d['pages'], str(upload / f"src-{d['id']}.pdf"))
    t0 = time.time()
    try:
        for attempt in range(1, 4):  # L4 capacity is sometimes briefly unavailable (HTTP 503)
            print(f'allocating {args.gpu} (attempt {attempt})', flush=True)
            try:
                colab('new', '-s', session, '--gpu', args.gpu, timeout=600, log=log)
                break
            except RuntimeError as exc:
                if '503' not in str(exc) or attempt == 3:
                    raise
                time.sleep(90)
        _, run['cu_rate'] = colab.balance(log)
        for d in docs:
            for attempt in range(1, 4):  # a slow link can time out one write; retry before giving up
                try:
                    colab('upload', '-s', session, str(upload / f"src-{d['id']}.pdf"),
                          f"/content/src-{d['id']}.pdf", timeout=900, log=log)
                    break
                except (RuntimeError, subprocess.TimeoutExpired):
                    if attempt == 3:
                        raise
                    time.sleep(20)
        jobs = out / 'jobs.json'
        jobs.write_text(json.dumps([dict(id=d['id'], pdf=f"/content/src-{d['id']}.pdf", pages=d['pages'],
                                         index=list(range(len(d['pages'])))) for d in docs]))
        colab('upload', '-s', session, str(jobs), '/content/jobs.json', log=log)
        print('installing model on VM (about 7 min)', flush=True)
        colab.stream('exec', '-s', session, '--timeout', '900', '-f', str(HERE / 'colab_vm/setup.py'),
                     timeout=1800, log=log)
        print(f'parsing {pages} pages', flush=True)
        colab('exec', '-s', session, '--timeout', '120', '--env', f'OT_WORKERS={args.workers}',
              '-f', str(HERE / 'colab_vm/parse.py'), timeout=300, log=log)
        wait_for_parse(colab, session, pages, log)
        for attempt in range(1, 4):
            try:
                colab('download', '-s', session, '/content/out.tgz', str(out / 'out.tgz'), timeout=1800, log=log)
                break
            except (RuntimeError, subprocess.TimeoutExpired):
                if attempt == 3:
                    raise
                time.sleep(60)
    finally:
        # Always ask the server, whatever failed: a VM that exists must be stopped. The
        # failure may be the user's own network, so keep trying for a while; never raise here.
        run['stopped'] = stop_session(colab, session, log)
        if not run['stopped']:
            print(f'WARNING: could not confirm {session} stopped; run `colab --config '
                  f'{out / "colab-sessions.json"} stop -s {session}` and check `colab usage`', flush=True)
        run['minutes'] = round((time.time() - t0) / 60, 1)
        try:
            after, _ = colab.balance(log)
        except Exception:
            after = None
        run['cu_after'] = after
        run['cu_spent'] = round(before - after, 2) if before is not None and after is not None else None
        run['cu_estimate'] = cu
        (out / 'run.json').write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding='utf-8')
        STATE.mkdir(parents=True, exist_ok=True)
        with (STATE / 'ledger.jsonl').open('a') as f:
            f.write(json.dumps(dict(started=started, out=str(out), pages=pages, gpu=args.gpu,
                                    minutes=run['minutes'], cu_spent=run['cu_spent'], cu_estimate=cu,
                                    smoke_test=args.smoke_test)) + '\n')
        log.close()

    finalize(out)


def safe_extract(archive, dest):
    """Extract only regular files/folders inside dest (Python without tarfile filters too)."""
    dest = dest.resolve()
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            target = (dest / member.name).resolve()
            if not (member.isfile() or member.isdir()) or dest not in (target, *target.parents):
                raise ValueError(f'Unsafe archive member: {member.name}')
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as src, target.open('wb') as f:
                    shutil.copyfileobj(src, f)


def finalize(out):
    """Unpack the downloaded results into per-document folders and run the checks.

    Safe to repeat with --finalize OUT if a local step failed after the VM was stopped:
    the paid GPU work is in OUT/out.tgz and needs no new VM.
    """
    run = json.loads((out / 'run.json').read_text(encoding='utf-8'))
    docs = run['sources']
    shutil.rmtree(out / 'upload', ignore_errors=True)  # page-subset copies of the sources
    if (out / 'out.tgz').is_file():
        shutil.rmtree(out / '_vm', ignore_errors=True)
        safe_extract(out / 'out.tgz', out / '_vm')
        for d in docs:
            src, dest = out / '_vm/out' / d['id'], out / d['folder']
            if dest.exists():
                raise SystemExit(f'{dest} already exists')
            src.rename(dest)
        shutil.rmtree(out / '_vm')
        (out / 'out.tgz').unlink()
    failed = pages = 0
    for d in docs:
        for js in (out / d['folder']).glob('page-*.json'):
            rec = json.loads(js.read_text(encoding='utf-8'))
            rec.update(source=d['path'], source_sha256=d['sha256'])
            failed += bool(rec.get('error'))
            pages += 1
            js.write_text(json.dumps(rec, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(dict(out=str(out), pages=pages, engine_errors=failed, minutes=run.get('minutes'),
                          cu_spent=run.get('cu_spent')), ensure_ascii=False), flush=True)
    subprocess.run([sys.executable, str(HERE / 'check_markdown.py'), 'check', str(out)], check=False)

if __name__ == '__main__':
    main()
