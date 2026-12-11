#!/usr/bin/env python3
"""Check OpenThai Markdown output and keep a cell-level error ledger.

check   flag pages: impossible table grids, numbers missing/extra against an
        independent reference (PDF text layer, else a Text-OCR cache), errors.
record  append one human/agent comparison (matched / corrected / uncertain) for
        a table cell or a whole table, guarded by the cell's current text.
export  write tables as CSV (Arabic digits) with recorded corrections applied.
stats   error types per engine across folders or the central ledger.

Flags are leads for visual checking, never proof of correctness.
"""
import argparse
import collections
import csv
import datetime
import json
from pathlib import Path
import sys

from markdown_tables import arabic, clean, grid_rows, grids, numbers, page_files, page_record, parse_cell, sha, significant

import os
LEDGER = Path(os.environ.get('OPENTHAI_MD_LEDGER') or Path.home() / '.local/share/openthai-ocr/markdown-reviews-ledger.jsonl')
REVIEWS = 'reviews-markdown.jsonl'
ERROR_TYPES = ('missing_value', 'wrong_value', 'extra_value', 'span_wrong', 'row_missing',
               'row_or_column_shift', 'header_wrong', 'text_wrong', 'other')
EDGE = 0.07  # ignore the top/bottom 7% of a text-layer page (running headers, page numbers)


def folders(paths):
    """Expand a Colab run folder (run.json + per-document subfolders) into page folders."""
    out = []
    for path in map(Path, paths):
        if (path / 'run.json').is_file() and not any(path.glob('page-*.md')):
            out += [p for p in sorted(path.iterdir()) if p.is_dir() and any(p.glob('page-*.md'))]
        else:
            out.append(path)
    return out


def reference_numbers(source, page, text_cache):
    """(kind, body numbers, whole-page numbers) from the PDF text layer, else a document.py Text cache.

    Missing numbers are judged against the body band; extra numbers against the whole page,
    so a running header or page number the model kept is not reported as invented.
    """
    if source and Path(source).suffix.lower() == '.pdf' and Path(source).is_file():
        import pypdfium2

        with pypdfium2.PdfDocument(str(source)) as doc:
            if page <= len(doc):
                p = doc[page - 1]
                width, height = p.get_size()
                tp = p.get_textpage()
                body = tp.get_text_bounded(0, height * EDGE, width, height * (1 - EDGE))
                if len(''.join(body.split())) >= 20:
                    return 'pdf_text_layer', numbers(body), numbers(tp.get_text_range())
    if text_cache:
        txt = Path(text_cache) / f'page-{page:04d}.txt'
        if txt.is_file():
            found = numbers(txt.read_text(encoding='utf-8'))
            return 'text_ocr_cache', found, found
    return None, [], []


def diff(body, whole, found):
    got = collections.Counter(found)
    missing = sorted((collections.Counter(body) - got).elements())
    extra = sorted((got - collections.Counter(whole)).elements())
    return missing, extra


def check(args):
    for folder in folders(args.folders):
        flagged, report = [], dict(folder=str(folder), checked_at=now(), pages={})
        for page, md in page_files(folder).items():
            record, text = page_record(md), md.read_text(encoding='utf-8')
            flags = {}
            if record.get('error'):
                flags['engine_error'] = record['error']
            if not text.strip():
                flags['empty'] = True
            bad = [dict(table=i, usual_width=t['usual_width'], overflow_rows=t['overflow_rows'],
                        short_header_rows=t['short_header_rows'])
                   for i, t in enumerate(grids(text), 1) if t['overflow_rows'] or t['short_header_rows']]
            if bad:
                flags['grid_inconsistent'] = bad
            kind, body, whole = reference_numbers(record.get('source'), page, args.text_cache)
            if kind:
                missing, extra = diff(body, whole, numbers(text))
                for key, values in (('numbers_missing', missing), ('numbers_extra', extra)):
                    major = [v for v in values if significant(v)]
                    minor = [v for v in values if not significant(v)]
                    if major:
                        flags[key] = major[:40]
                    if minor:
                        flags[key + '_minor'] = minor[:40]
            else:
                flags['no_number_reference'] = True
            report['pages'][page] = dict(reference=kind, md_sha256=sha(md), flags=flags)
            weight = (5 * bool(flags.get('engine_error') or flags.get('empty')) + 3 * len(bad)
                      + len(flags.get('numbers_missing', [])) + len(flags.get('numbers_extra', [])) / 2)
            if weight:
                flagged.append((weight, page, flags))
        flagged.sort(key=lambda x: (-x[0], x[1]))
        report['flagged_pages'] = [p for _, p, _ in flagged]
        (folder / 'checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
        lines = [f'# Markdown checks: {folder.name}', '',
                 f'pages {len(report["pages"])}, flagged {len(flagged)} (leads for visual checking, not proof)', '']
        for weight, page, flags in flagged:
            parts = []
            if 'grid_inconsistent' in flags:
                parts.append('grid ' + ', '.join(
                    f"t{b['table']} (usual {b['usual_width']} cols" + (f"; rows {b['overflow_rows']} overflow" if b['overflow_rows'] else '')
                    + (f"; header rows {b['short_header_rows']} short" if b['short_header_rows'] else '') + ')'
                    for b in flags['grid_inconsistent']))
            if 'numbers_missing' in flags:
                parts.append('missing ' + ' '.join(flags['numbers_missing'][:8]))
            if 'numbers_extra' in flags:
                parts.append('extra ' + ' '.join(flags['numbers_extra'][:8]))
            for key in ('engine_error', 'empty'):
                if key in flags:
                    parts.append(key)
            lines.append(f'- p{page}: ' + '; '.join(parts))
        (folder / 'checks.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        no_ref = sum(1 for p in report['pages'].values() if p['flags'].get('no_number_reference'))
        print(json.dumps(dict(folder=str(folder), pages=len(report['pages']), flagged=len(flagged),
                              top=[p for _, p, _ in flagged[:15]], pages_without_number_reference=no_ref,
                              report=str(folder / 'checks.md')), ensure_ascii=False))


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def record(args):
    folder = Path(args.folder)
    md = folder / f'page-{args.page:04d}.md'
    if not md.is_file():
        raise SystemExit(f'No {md.name} in {folder}')
    tables = grids(md.read_text(encoding='utf-8'))
    if not 1 <= args.table <= len(tables):
        raise SystemExit(f'Page {args.page} has {len(tables)} table(s)')
    table = tables[args.table - 1]
    if args.verdict != 'matched' and not args.type:
        raise SystemExit('--type is required for corrected/uncertain records')
    if args.verdict == 'corrected' and not (args.cell and args.after is not None) and not args.table_csv:
        raise SystemExit('A correction needs --cell with --after, or --table-csv for a structural fix')
    entry = dict(folder=str(folder.resolve()), page=args.page, table=args.table, verdict=args.verdict,
                 error_type=args.type, evidence=args.evidence, checker=args.checker, checked_at=now(),
                 md_sha256=sha(md), engine=engine(page_record(md)), source=page_record(md).get('source'))
    if args.cell:
        r, c = parse_cell(args.cell)
        anchor = table['spans'].get((r, c))
        current = table['cells'].get(anchor, '') if anchor else ''
        if args.before is None or clean(args.before) != current:
            raise SystemExit(f'--before must equal the current cell text: {current!r}')
        entry.update(cell=f'R{r}C{c}', before=current, after=None if args.after is None else clean(args.after))
    if args.table_csv:
        with open(args.table_csv, encoding='utf-8-sig', newline='') as f:
            entry['table_rows'] = [[clean(v) for v in row] for row in csv.reader(f)]
    if args.checked_cells:
        entry['checked_cells'] = args.checked_cells
    line = json.dumps(entry, ensure_ascii=False)
    with (folder / REVIEWS).open('a', encoding='utf-8') as f:
        f.write(line + '\n')
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open('a', encoding='utf-8') as f:
        f.write(line + '\n')
    print(json.dumps(dict(recorded=entry.get('cell') or f"table {args.table}", verdict=args.verdict), ensure_ascii=False))


def engine(rec):
    pins = rec.get('pins') or {}
    return pins.get('model') or ('openthai-markdown-2.1-gguf' if pins.get('gguf') else 'unknown')


def load_reviews(folder):
    path = Path(folder) / REVIEWS
    if not path.is_file():
        return []
    return [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines() if l.strip()]


def export(args):
    for folder in folders(args.folders):
        reviews = load_reviews(folder)
        out = folder / 'tables'
        out.mkdir(exist_ok=True)
        index = []
        for page, md in page_files(folder).items():
            digest = sha(md)
            for t, table in enumerate(grids(md.read_text(encoding='utf-8')), 1):
                mine = [r for r in reviews if r['page'] == page and r['table'] == t]
                stale = [r for r in mine if r['md_sha256'] != digest]
                live = [r for r in mine if r['md_sha256'] == digest]
                rows = grid_rows(table)
                status = 'unreviewed'
                structural = [r for r in live if r.get('table_rows')]
                if structural:
                    rows, status = structural[-1]['table_rows'], 'structure_corrected'
                for r in live:
                    if r.get('cell') and r['verdict'] == 'corrected' and not structural:
                        row, col = parse_cell(r['cell'])
                        while len(rows) < row:
                            rows.append([''] * len(rows[0] if rows else []))
                        while len(rows[row - 1]) < col:
                            rows[row - 1].append('')
                        rows[row - 1][col - 1] = r['after']
                        status = 'cells_corrected'
                if live and status == 'unreviewed':
                    status = 'reviewed'
                if any(r['verdict'] == 'uncertain' for r in live):
                    status += '+uncertain'
                if (table['overflow_rows'] or table['short_header_rows']) and not structural:
                    status += '+grid_inconsistent'
                name = f'page-{page:04d}-t{t}.csv'
                with (out / name).open('w', encoding='utf-8', newline='') as f:
                    csv.writer(f).writerows([[arabic(v) for v in row] for row in rows])
                index.append(dict(file=name, page=page, table=t, status=status, stale_reviews=len(stale)))
        (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding='utf-8')
        counts = collections.Counter(i['status'] for i in index)
        print(json.dumps(dict(folder=str(folder), tables=len(index), status=counts), ensure_ascii=False))


def stats(args):
    if args.folders:
        entries = [e for f in folders(args.folders) for e in load_reviews(f)]
    else:
        entries = [json.loads(l) for l in LEDGER.read_text(encoding='utf-8').splitlines() if l.strip()] if LEDGER.is_file() else []
    table = collections.defaultdict(collections.Counter)
    for e in entries:
        bucket = table[e.get('engine', 'unknown')]
        bucket[e['verdict']] += 1
        bucket['checked_cells'] += e.get('checked_cells', 0)
        if e.get('error_type'):
            bucket['type:' + e['error_type']] += 1
    print(json.dumps({k: dict(v) for k, v in table.items()}, ensure_ascii=False, indent=1))


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = cli.add_subparsers(dest='command', required=True)
    c = sub.add_parser('check', help='Flag pages for visual checking')
    c.add_argument('folders', nargs='+')
    c.add_argument('--text-cache', help='document.py cache for scanned PDFs without a text layer')
    r = sub.add_parser('record', help='Append one actual comparison to the error ledger')
    r.add_argument('folder')
    r.add_argument('--page', type=int, required=True)
    r.add_argument('--table', type=int, required=True)
    r.add_argument('--cell', help='R<row>C<col>, 1-based after span expansion')
    r.add_argument('--before', help='Current cell text (guards against editing the wrong cell)')
    r.add_argument('--after', help='Value read from the source image')
    r.add_argument('--table-csv', help='Whole corrected table (structural errors)')
    r.add_argument('--verdict', choices=('matched', 'corrected', 'uncertain'), required=True)
    r.add_argument('--type', choices=ERROR_TYPES)
    r.add_argument('--checked-cells', type=int, help='How many cells this comparison covered')
    r.add_argument('--evidence', required=True, help='What was compared with what')
    r.add_argument('--checker', required=True, help='Who compared (role/agent), not a guess')
    e = sub.add_parser('export', help='Tables as CSV with corrections applied')
    e.add_argument('folders', nargs='+')
    s = sub.add_parser('stats', help='Error types per engine')
    s.add_argument('folders', nargs='*')
    args = cli.parse_args()
    dict(check=check, record=record, export=export, stats=stats)[args.command](args)


if __name__ == '__main__':
    sys.exit(main())
