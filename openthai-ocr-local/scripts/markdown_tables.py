"""Shared helpers for OpenThai Markdown output: table grids, numbers, page files."""
import collections
import hashlib
import json
import re
from pathlib import Path

THAI_DIGITS = str.maketrans('๐๑๒๓๔๕๖๗๘๙', '0123456789')
NUMBER = re.compile(r'\d[\d,]*(?:\.\d+)?')


def arabic(text):
    return (text or '').translate(THAI_DIGITS)


def clean(text):
    return re.sub(r'\s+', ' ', arabic(text)).strip()


def numbers(text):
    """Numbers in visible text (Thai digits normalised, trailing commas dropped)."""
    visible = re.sub(r'<[^>]+>', ' ', arabic(text))
    return [n.rstrip(',') for n in NUMBER.findall(visible) if n.rstrip(',')]


def significant(value):
    """Numbers worth a missing/extra flag: grouped, decimal or 3+ digits (not list markers 1, 2, 3)."""
    return ',' in value or '.' in value or len(value) >= 3


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def page_files(folder):
    """{page: Path(page-NNNN.md)} for one Markdown output folder."""
    out = {}
    for md in sorted(Path(folder).glob('page-*.md')):
        out[int(md.stem.split('-')[1])] = md
    return out


def page_record(md):
    path = md.with_suffix('.json')
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def grids(markdown):
    """Each HTML table as dict(cells={(r,c): text at anchor}, spans={(r,c): anchor}, widths=[per row]).

    Rows/columns are 1-based positions after expanding rowspan/colspan; a spanned
    position points at its anchor cell. Widths differing between rows mean the
    model produced an impossible grid (missing/extra cell or wrong span).
    """
    from bs4 import BeautifulSoup

    tables = []
    for table in BeautifulSoup(markdown, 'html.parser').find_all('table'):
        cells, spans, widths = {}, {}, []
        for r, tr in enumerate(table.find_all('tr'), 1):
            c = 1
            for cell in tr.find_all(['td', 'th']):
                while (r, c) in spans:
                    c += 1
                try:
                    rs, cs = max(1, int(cell.get('rowspan', 1))), max(1, int(cell.get('colspan', 1)))
                except ValueError:
                    rs = cs = 1
                cells[(r, c)] = clean(cell.get_text(' '))
                for i in range(rs):
                    for j in range(cs):
                        spans[(r + i, c + j)] = (r, c)
                c += cs
            widths.append(max([k[1] for k in spans if k[0] == r] or [0]))
        rows = len(widths)
        # Rows wider than the usual width that carry text there mean a shifted/overflowing row
        # (e.g. a value pushed past a wrong rowspan). Short rows or extra empty cells are left alone.
        usual = collections.Counter(widths).most_common(1)[0][0] if widths else 0
        overflow = [r for r in range(1, rows + 1) if any(
            cells.get((r, c)) for c in range(usual + 1, widths[r - 1] + 1))]
        # A header row narrower than the body usually means a wrong colspan in the heading.
        short_head = [r for r in range(1, min(3, rows) + 1)
                      if widths[r - 1] < usual and any(cells.get((r, c)) for c in range(1, usual + 1))]
        tables.append(dict(cells=cells, spans=spans, widths=widths, usual_width=usual,
                           overflow_rows=overflow, short_header_rows=short_head, rows=rows))
    return tables


def grid_rows(table):
    """Rectangular list of rows; spanned positions repeat nothing (empty string)."""
    width = max(table['widths'] or [0])
    return [[table['cells'].get((r, c), '') for c in range(1, width + 1)]
            for r in range(1, table['rows'] + 1)]


def parse_cell(ref):
    match = re.fullmatch(r'R(\d+)C(\d+)', ref.upper())
    if not match:
        raise ValueError('Cell must look like R12C3 (1-based row/column after span expansion)')
    return int(match[1]), int(match[2])
