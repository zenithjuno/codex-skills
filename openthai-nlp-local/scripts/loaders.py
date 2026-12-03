#!/usr/bin/env python3
"""Unified read-only loaders for OpenThai OCR caches, DOCX, Markdown, text, and stdin."""
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

THAI_TO_ARABIC = str.maketrans('๐๑๒๓๔๕๖๗๘๙', '0123456789')
W_NS = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load_json(path, default=None):
    if not path.exists() and default is not None:
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def normalize_digits(text):
    return text.translate(THAI_TO_ARABIC)


def normalize_text(text):
    """Normalize Unicode NFC, Thai->Arabic digits, case, and whitespace."""
    return ' '.join(normalize_digits(unicodedata.normalize('NFC', text)).casefold().split())


def pages_from(spec, total):
    if not spec:
        return list(range(1, total + 1))
    chosen = set()
    for part in spec.split(','):
        bounds = part.strip().split('-')
        if len(bounds) == 1:
            start = end = int(bounds[0])
        elif len(bounds) == 2:
            start, end = map(int, bounds)
        else:
            raise ValueError('Invalid page range')
        if not 1 <= start <= end <= total:
            raise ValueError(f'Pages must be within 1..{total}')
        chosen.update(range(start, end + 1))
    return sorted(chosen)


def valid_page(result, number):
    return (
        isinstance(result, dict)
        and result.get('page') == number
        and isinstance(result.get('text'), str)
        and isinstance(result.get('lines'), list)
        and isinstance(result.get('dropped'), list)
        and all(
            isinstance(line, dict) and isinstance(line.get('text'), str)
            for line in result['lines'] + result['dropped']
        )
    )


def raw_lines(result):
    return {f'L{i}': line for i, line in enumerate(result['lines'], 1)} | {
        f'D{i}': line for i, line in enumerate(result['dropped'], 1)
    }


def current_reviews(cache, results):
    return [
        r for r in load_json(cache / 'reviews.json', [])
        if str(r.get('page')) in results and r.get('result_hash') == digest(results[str(r['page'])])
    ]


def effective_lines(result, reviews, include_box=False):
    changes = {}
    for review in reviews:
        if review.get('page') == result.get('page'):
            for edit in review.get('corrections', []):
                changes[edit['line']] = edit['after']
    ordered = []
    for label, line in raw_lines(result).items():
        if label.startswith('D') and label not in changes:
            continue
        box = line.get('box')
        x = min(point[0] for point in box) if box else 0
        row = line.get('row', len(ordered))
        ordered.append((row, x, label, changes.get(label, line['text']), box))
    ordered.sort(key=lambda item: (item[0], item[1]))
    if include_box:
        return [(label, text, box) for _, _, label, text, box in ordered]
    return [(label, text) for _, _, label, text, _ in ordered]


BULLET_START_RE = re.compile(
    r'^\s*(?:[-–—•●▪▫■□◆◇►▶✓✔\*]|(?:\d{1,2}|[ก-ฮ])\s*[.)]|\(\d{1,2}\)|๑(?=[ก-ฮA-Za-z]))'
)


def _box_bounds(box):
    if not box or not isinstance(box, list):
        return None
    try:
        ys = [pt[1] for pt in box]
    except (TypeError, IndexError):
        return None
    if not ys:
        return None
    y0, y1 = min(ys), max(ys)
    return y0, y1, max(1.0, float(y1 - y0))


def split_ocr_blocks(lines_with_box):
    """Group [(line_id, text, box), ...] into logical slide/prose blocks."""
    blocks = []
    current = []
    prev_box = None
    for line_id, text, box in lines_with_box:
        stripped = text.strip()
        if not stripped:
            continue
        start_new = False
        if current:
            if BULLET_START_RE.match(stripped):
                start_new = True
            else:
                pb = _box_bounds(prev_box)
                cb = _box_bounds(box)
                if pb is not None and cb is not None:
                    py0, py1, ph = pb
                    cy0, _, ch = cb
                    if cy0 - py1 > 0.75 * min(ph, ch):
                        start_new = True
                    elif cy0 < py0 - 0.5 * ph:
                        start_new = True
                    elif max(ph, ch) / max(1.0, min(ph, ch)) >= 1.35:
                        start_new = True
        if start_new and current:
            blocks.append(current)
            current = []
        current.append((line_id, text))
        prev_box = box
    if current:
        blocks.append(current)
    return blocks


def _page_review_status(reviews, page):
    for scope in ('full_page', 'task_relevant_region'):
        matching = [r for r in reviews if r.get('page') == page and r.get('scope') == scope]
        if matching and matching[-1].get('verdict') in ('matched', 'corrected'):
            return scope
    all_for_page = [r for r in reviews if r.get('page') == page]
    if all_for_page and all_for_page[-1].get('verdict') == 'uncertain':
        return 'uncertain'
    return 'unreviewed'


def _is_ascii_alnum(ch):
    return ch.isascii() and ch.isalnum()


def _is_thai(ch):
    return '\u0e00' <= ch <= '\u0e7f'


def join_lines_with_spans(lines, mode='ocr'):
    """Join [(line_id, text), ...] into text plus [(start, end, line_id), ...].

    In 'ocr' mode, Thai-to-Thai line wraps join without spaces so wrapped Thai words
    stay intact, while ASCII/Thai, bracket, and ASCII-to-ASCII transitions keep a space.
    In 'block' mode, blocks are separated by newlines.
    """
    parts = []
    spans = []
    pos = 0
    for idx, (line_id, raw) in enumerate(lines):
        text = raw.strip() if mode == 'ocr' else raw
        if not text:
            continue
        if parts:
            prev = parts[-1]
            if mode == 'ocr':
                p_ch, c_ch = prev[-1], text[0]
                need_space = (
                    (_is_ascii_alnum(p_ch) and _is_ascii_alnum(c_ch))
                    or ((_is_ascii_alnum(p_ch) or p_ch in ')]') and _is_thai(c_ch))
                    or (_is_thai(p_ch) and (_is_ascii_alnum(c_ch) or c_ch in '(['))
                    or (_is_ascii_alnum(p_ch) and c_ch in '([')
                )
                sep = ' ' if need_space else ''
            else:
                sep = '\n'
            if sep:
                parts.append(sep)
                pos += len(sep)
        start = pos
        parts.append(text)
        pos += len(text)
        spans.append((start, pos, line_id))
    return ''.join(parts), spans


def span_to_line_range(spans, start, end):
    """Map character offsets [start, end) to a compact citation like 'L4-L6' or 'L4'."""
    hit_ids = [lid for s, e, lid in spans if e > start and s < end]
    if not hit_ids:
        return None
    if len(hit_ids) == 1:
        return hit_ids[0]
    return f'{hit_ids[0]}-{hit_ids[-1]}'


def _load_ocr_cache(cache_dir, pages_spec=None):
    manifest = load_json(cache_dir / 'manifest.json')
    total_pages = int(manifest['total_pages'])
    pages = pages_from(pages_spec, total_pages)
    results = {}
    incomplete_units = []
    page_hashes = {}
    for n in pages:
        page_path = cache_dir / f'page-{n:04d}.json'
        try:
            result = load_json(page_path)
            if not valid_page(result, n):
                raise ValueError('Invalid page result')
        except (OSError, ValueError, TypeError) as err:
            incomplete_units.append({'page': n, 'error': str(err)})
            continue
        results[str(n)] = result
        page_hashes[str(n)] = digest(result)

    reviews = current_reviews(cache_dir, results)
    units = []
    for n in pages:
        key = str(n)
        if key not in results:
            continue
        lines_box = effective_lines(results[key], reviews, include_box=True)
        lines = [(lid, txt) for lid, txt, _ in lines_box]
        blocks = split_ocr_blocks(lines_box)
        units.append({
            'unit_id': f'page-{n}',
            'label': f'Page {n}',
            'page': n,
            'review_status': _page_review_status(reviews, n),
            'heading': '',
            'lines': lines,
            'blocks': blocks,
        })

    fingerprint = digest({
        'source_type': 'ocr_cache',
        'identity': manifest.get('identity'),
        'pages': pages,
        'page_hashes': page_hashes,
        'reviews_hash': digest(reviews),
    })
    return {
        'source_type': 'ocr_cache',
        'source_path': str(cache_dir.resolve()),
        'source_fingerprint': fingerprint,
        'total_units': len(pages),
        'incomplete_units': incomplete_units,
        'units': units,
    }


def _extract_p_text(elem):
    chunks = []
    for node in elem.iter():
        tag = node.tag
        if tag == f'{W_NS}t' and node.text:
            chunks.append(node.text)
        elif tag == f'{W_NS}tab':
            chunks.append(' ')
        elif tag in (f'{W_NS}br', f'{W_NS}cr'):
            chunks.append(' ')
    return ' '.join(''.join(chunks).split())


def _load_docx(docx_path):
    with zipfile.ZipFile(docx_path, 'r') as zf:
        xml_bytes = zf.read('word/document.xml')
    root = ET.fromstring(xml_bytes)
    body = root.find(f'{W_NS}body')
    if body is None:
        raise ValueError('Invalid DOCX: missing w:body')

    lines = []
    p_idx = 0
    t_idx = 0
    for child in body:
        if child.tag == f'{W_NS}p':
            text = _extract_p_text(child)
            if text:
                p_idx += 1
                lines.append((f'P{p_idx}', text))
        elif child.tag == f'{W_NS}tbl':
            t_idx += 1
            r_idx = 0
            for tr in child.findall(f'{W_NS}tr'):
                cells = []
                for tc in tr.findall(f'{W_NS}tc'):
                    cell_parts = [_extract_p_text(p) for p in tc.findall(f'.//{W_NS}p')]
                    cell_text = ' '.join(part for part in cell_parts if part)
                    if cell_text:
                        cells.append(cell_text)
                if cells:
                    r_idx += 1
                    lines.append((f'T{t_idx}R{r_idx}', ' · '.join(cells)))

    file_hash = hashlib.sha256(docx_path.read_bytes()).hexdigest()
    fingerprint = digest({'source_type': 'docx', 'sha256': file_hash})
    return {
        'source_type': 'docx',
        'source_path': str(docx_path.resolve()),
        'source_fingerprint': fingerprint,
        'total_units': 1,
        'incomplete_units': [],
        'units': [{
            'unit_id': 'doc',
            'label': docx_path.name,
            'page': None,
            'review_status': None,
            'heading': '',
            'lines': lines,
        }],
    }


def _load_text_lines(text, source_type, source_path):
    raw_lines_list = text.splitlines()
    lines = [(f'L{i}', line.strip()) for i, line in enumerate(raw_lines_list, 1) if line.strip()]
    units = []
    if source_type == 'markdown':
        # Group by top-level/subheadings for cleaner section digest & citations.
        current_heading = ''
        current_lines = []
        sec_idx = 0
        for line_id, line_text in lines:
            m = re.match(r'^(#{1,6})\s+(.+)$', line_text)
            if m and current_lines:
                sec_idx += 1
                units.append({
                    'unit_id': f'sec-{sec_idx}',
                    'label': current_heading or f'Section {sec_idx}',
                    'page': None,
                    'review_status': None,
                    'heading': current_heading,
                    'lines': current_lines,
                })
                current_lines = []
            if m:
                current_heading = m.group(2).strip()
            current_lines.append((line_id, line_text))
        if current_lines or not units:
            sec_idx += 1
            units.append({
                'unit_id': f'sec-{sec_idx}',
                'label': current_heading or f'Section {sec_idx}',
                'page': None,
                'review_status': None,
                'heading': current_heading,
                'lines': current_lines,
            })
    else:
        units.append({
            'unit_id': 'doc',
            'label': Path(source_path).name if source_path != '<stdin>' else 'stdin',
            'page': None,
            'review_status': None,
            'heading': '',
            'lines': lines,
        })

    fingerprint = digest({'source_type': source_type, 'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest()})
    return {
        'source_type': source_type,
        'source_path': source_path,
        'source_fingerprint': fingerprint,
        'total_units': len(units),
        'incomplete_units': [],
        'units': units,
    }


def load_input(input_arg, pages_spec=None, raw_text=None):
    """Detect and load an OpenThai OCR cache directory, .docx, .md, .txt, or stdin."""
    if raw_text is not None or str(input_arg) == '-':
        text = raw_text if raw_text is not None else input_arg
        return _load_text_lines(text, 'stdin', '<stdin>')

    path = Path(input_arg)
    if not path.exists():
        raise FileNotFoundError(f'Input not found: {path}')

    if path.is_dir():
        if not (path / 'manifest.json').exists():
            raise ValueError(f'Directory is not an OpenThai OCR cache (missing manifest.json): {path}')
        return _load_ocr_cache(path, pages_spec=pages_spec)

    if pages_spec:
        raise ValueError('--pages is only valid for an OpenThai OCR cache directory')

    suffix = path.suffix.lower()
    if suffix == '.docx':
        return _load_docx(path)
    if suffix in ('.md', '.markdown'):
        return _load_text_lines(path.read_text(encoding='utf-8'), 'markdown', str(path.resolve()))
    return _load_text_lines(path.read_text(encoding='utf-8'), 'text', str(path.resolve()))


def _natural_key(name):
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r'(\d+)', name)]


def resolve_inputs(input_args):
    """Resolve one or more paths into ([(source_name, path_str), ...], skipped_subdirs)."""
    resolved = []
    seen_paths = set()
    skipped = []

    for arg in input_args:
        if str(arg) == '-':
            resolved.append(('stdin', '-'))
            continue
        p = Path(arg)
        if not p.exists():
            raise FileNotFoundError(f'Input not found: {p}')
        if p.is_dir():
            if (p / 'manifest.json').exists():
                rp = str(p.resolve())
                if rp not in seen_paths:
                    seen_paths.add(rp)
                    resolved.append((p.name or 'cache', rp))
            else:
                children = sorted((d for d in p.iterdir() if d.is_dir()), key=lambda d: _natural_key(d.name))
                found_child = False
                for sub in children:
                    if (sub / 'manifest.json').exists() and any(sub.glob('page-*.json')):
                        found_child = True
                        rp = str(sub.resolve())
                        if rp not in seen_paths:
                            seen_paths.add(rp)
                            resolved.append((sub.name, rp))
                    else:
                        skipped.append(sub.name)
                if not found_child:
                    raise ValueError(f'No valid OpenThai OCR caches found under: {p}')
        else:
            rp = str(p.resolve())
            if rp not in seen_paths:
                seen_paths.add(rp)
                resolved.append((p.name, rp))

    # Ensure unique source_name if multiple distinct directories share the same basename.
    name_counts = {}
    unique_resolved = []
    for name, rp in resolved:
        count = name_counts.get(name, 0) + 1
        name_counts[name] = count
        final_name = name if count == 1 else f'{name}#{count}'
        unique_resolved.append((final_name, rp))
    return unique_resolved, skipped


def load_plain_text(input_arg):
    """Read raw UTF-8 text from a file path, .docx, OCR cache, or '-' stdin for redact/check."""
    if str(input_arg) == '-':
        import sys
        return sys.stdin.read(), 'stdin'
    path = Path(input_arg)
    if not path.exists():
        raise FileNotFoundError(f'Input not found: {path}')
    if path.is_dir():
        doc = _load_ocr_cache(path)
        parts = []
        for u in doc['units']:
            block_texts = []
            for block in u.get('blocks') or [u['lines']]:
                bt, _ = join_lines_with_spans(block, mode='ocr')
                if bt:
                    block_texts.append(bt)
            if block_texts:
                parts.append(f"=== {u['label']} ===\n" + '\n'.join(block_texts))
        return '\n\n'.join(parts), 'ocr_cache'
    if path.suffix.lower() == '.docx':
        doc = _load_docx(path)
        return '\n'.join(t for _, t in doc['units'][0]['lines']), 'docx'
    return path.read_text(encoding='utf-8'), 'text'
