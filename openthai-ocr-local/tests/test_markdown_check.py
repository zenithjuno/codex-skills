"""Markdown checker, error ledger and Colab gates; run with the Markdown interpreter
(~/.local/share/openthai-ocr/markdown/venv/bin/python). No network, no VM."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
try:
    import bs4  # noqa: F401  (only the Markdown interpreter has it)
except ImportError:
    raise unittest.SkipTest('run with ~/.local/share/openthai-ocr/markdown/venv/bin/python')
from markdown_tables import grids, numbers, significant  # noqa: E402
import read_markdown_colab as colab  # noqa: E402

GOOD = '<table><tr><th>ชั้น</th><th>อัตรา</th><th>รวม</th></tr><tr><td>ประถม</td><td>๑,๒๐๐</td><td>๓๔๐</td></tr></table>'
OVERFLOW = ('<table><tr><th>ชั้น</th><th>อัตรา</th><th>รวม</th></tr>'
            '<tr><td>ประถม</td><td rowspan="2">-</td><td rowspan="2"></td></tr>'
            '<tr><td>ม.ต้น</td><td>880</td></tr>'
            '<tr><td>ม.ปลาย</td><td>1</td><td>2</td></tr></table>')
SHORT_HEAD = ('<table><tr><th>ชั้น</th><th colspan="1">ภาคเรียน</th></tr>'
              '<tr><td>ก</td><td>1</td><td>2</td></tr><tr><td>ข</td><td>3</td><td>4</td></tr></table>')
EXTRA_EMPTY = ('<table><tr><td>ก</td><td>1</td></tr><tr><td>ข</td><td>2</td><td></td></tr>'
               '<tr><td>ค</td><td>3</td></tr></table>')


def run(*args, env=None):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=env)


class Tables(unittest.TestCase):
    def test_numbers_normalise_thai_digits_and_skip_attributes(self):
        self.assertEqual(numbers('<td colspan="4">๑,๒๐๐ บาท</td> 3.5,'), ['1,200', '3.5'])
        self.assertFalse(significant('2'))
        self.assertTrue(significant('340'))

    def test_overflow_short_header_and_harmless_empty_cell(self):
        self.assertEqual(grids(GOOD)[0]['overflow_rows'], [])
        self.assertEqual(grids(OVERFLOW)[0]['overflow_rows'], [3])
        self.assertEqual(grids(SHORT_HEAD)[0]['short_header_rows'], [1])
        t = grids(EXTRA_EMPTY)[0]
        self.assertEqual((t['overflow_rows'], t['short_header_rows']), ([], []))


class Ledger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / 'md'
        self.dir.mkdir()
        (self.dir / 'page-0001.md').write_text(OVERFLOW, encoding='utf-8')
        (self.dir / 'page-0001.json').write_text(json.dumps(dict(page=1, pins=dict(model='m@1'))))
        self.env = {**os.environ, 'OPENTHAI_MD_LEDGER': str(Path(self.tmp.name) / 'ledger.jsonl')}

    def tearDown(self):
        self.tmp.cleanup()

    def cm(self, *args):
        return run(SCRIPTS / 'check_markdown.py', *args, env=self.env)

    def test_check_flags_overflow_without_reference(self):
        out = json.loads(self.cm('check', self.dir).stdout)
        self.assertEqual(out['top'], [1])
        flags = json.loads((self.dir / 'checks.json').read_text())['pages']['1']['flags']
        self.assertIn('grid_inconsistent', flags)
        self.assertTrue(flags['no_number_reference'])

    def test_record_guards_cell_text_and_export_applies(self):
        bad = self.cm('record', self.dir, '--page', 1, '--table', 1, '--cell', 'R3C2', '--before', '999',
                      '--after', '880', '--verdict', 'corrected', '--type', 'wrong_value',
                      '--evidence', 'x', '--checker', 't')
        self.assertNotEqual(bad.returncode, 0)
        ok = self.cm('record', self.dir, '--page', 1, '--table', 1, '--cell', 'R2C3', '--before', '',
                     '--after', '๓๔๐', '--verdict', 'corrected', '--type', 'missing_value',
                     '--evidence', 'image row 2', '--checker', 't')
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.cm('export', self.dir)
        rows = list(csv.reader((self.dir / 'tables/page-0001-t1.csv').open(encoding='utf-8')))
        self.assertEqual(rows[1][2], '340')  # Arabic digits in exports
        index = json.loads((self.dir / 'tables/index.json').read_text())
        self.assertIn('cells_corrected', index[0]['status'])
        self.assertIn('grid_inconsistent', index[0]['status'])
        stats = json.loads(self.cm('stats').stdout)
        self.assertEqual(stats['m@1']['type:missing_value'], 1)

    def test_structural_csv_replaces_table_and_goes_stale_when_page_changes(self):
        fix = Path(self.tmp.name) / 'fix.csv'
        fix.write_text('ชั้น,อัตรา,รวม\nประถม,-,340\nม.ต้น,-,880\nม.ปลาย,1,2\n', encoding='utf-8')
        self.cm('record', self.dir, '--page', 1, '--table', 1, '--table-csv', fix, '--verdict', 'corrected',
                '--type', 'span_wrong', '--evidence', 'whole table vs image', '--checker', 't')
        self.cm('export', self.dir)
        self.assertEqual(json.loads((self.dir / 'tables/index.json').read_text())[0]['status'], 'structure_corrected')
        (self.dir / 'page-0001.md').write_text(OVERFLOW + ' ', encoding='utf-8')
        self.cm('export', self.dir)
        entry = json.loads((self.dir / 'tables/index.json').read_text())[0]
        self.assertEqual(entry['stale_reviews'], 1)
        self.assertNotEqual(entry['status'], 'structure_corrected')


    def test_run_folder_with_pages_at_top_level_is_exported(self):
        (self.dir / 'run.json').write_text(json.dumps(dict(sources=[dict(folder='.')])))
        self.cm('record', self.dir, '--page', 1, '--table', 1, '--verdict', 'matched',
                '--evidence', 'pilot run folder', '--checker', 't')
        self.cm('export', self.dir)
        self.assertEqual(json.loads((self.dir / 'tables/index.json').read_text())[0]['page'], 1)


class ColabGates(unittest.TestCase):
    def setUp(self):
        import pypdfium2
        self.tmp = tempfile.TemporaryDirectory()
        self.pdf = Path(self.tmp.name) / 'blank.pdf'
        doc = pypdfium2.PdfDocument.new()
        for _ in range(colab.MIN_PAGES):
            doc.new_page(595, 842)
        doc.save(str(self.pdf))
        self.env = {**os.environ, 'HOME': self.tmp.name, 'PATH': '/usr/bin:/bin'}  # no colab CLI reachable

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, *args):
        return run(SCRIPTS / 'read_markdown_colab.py', *args, '--out', Path(self.tmp.name) / 'out', env=self.env)

    def test_requires_public_confirmation(self):
        self.assertIn('--confirm-public', self.go(self.pdf).stderr)

    def test_small_batch_refused_large_batch_estimated(self):
        small = self.go(f'{self.pdf}#1-299', '--confirm-public')
        self.assertIn('at least', small.stderr)
        dry = self.go(self.pdf, '--confirm-public', '--dry-run')
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(json.loads(dry.stdout)['pages'], colab.MIN_PAGES)
        self.assertFalse((Path(self.tmp.name) / 'out').exists())

    def test_unsafe_archive_member_is_rejected(self):
        import io
        import tarfile
        bad = Path(self.tmp.name) / 'bad.tgz'
        with tarfile.open(bad, 'w:gz') as tar:
            info = tarfile.TarInfo('../escape.txt')
            info.size = 1
            tar.addfile(info, io.BytesIO(b'x'))
        with self.assertRaises(ValueError):
            colab.safe_extract(bad, Path(self.tmp.name) / 'dest')
        self.assertFalse((Path(self.tmp.name) / 'escape.txt').exists())

    def test_upload_subset_keeps_only_selected_pages(self):
        import pypdfium2
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp) / 'src.pdf', Path(tmp) / 'small.pdf'
            doc = pypdfium2.PdfDocument.new()
            for width in range(100, 600, 100):  # page n is (n * 100) points wide
                doc.new_page(width, 200)
            doc.save(str(src))
            doc.close()
            colab.subset_pdf(str(src), [2, 5], str(dest))
            with pypdfium2.PdfDocument(str(dest)) as small:
                self.assertEqual([round(small[i].get_width()) for i in range(len(small))], [200, 500])

    def test_network_drop_retries_poll_and_stop(self):
        class Fake:
            def __init__(self, replies):
                self.replies, self.calls = list(replies), []

            def __call__(self, *args, **kw):
                self.calls.append(args[0])
                reply = self.replies.pop(0)
                if isinstance(reply, Exception):
                    raise reply
                return reply

        log = open(os.devnull, 'w')
        poll = Fake([RuntimeError('Failed to resolve host'),
                     '{"pages": 2, "errors": 0, "packed": false, "failed": false, "tail": []}',
                     '{"pages": 3, "errors": 0, "packed": true, "failed": false, "tail": []}'])
        self.assertTrue(colab.wait_for_parse(poll, 's1', 3, log, poll=0)['packed'])
        stop = Fake([RuntimeError('Failed to resolve host'), 's1 L4', 'stopped', 'No active sessions'])
        self.assertTrue(colab.stop_session(stop, 's1', log, tries=5, pause=0))
        self.assertEqual(stop.calls, ['sessions', 'sessions', 'stop', 'sessions'])
        self.assertFalse(colab.stop_session(Fake([RuntimeError('down')] * 3), 's1', log, tries=3, pause=0))

    def test_caps_refuse_before_any_vm(self):
        capped = self.go(self.pdf, '--confirm-public', '--max-cu', '0.1')
        self.assertIn('per-run cap', capped.stderr)
        smoke = self.go(f'{self.pdf}#1-6', '--confirm-public', '--smoke-test')
        self.assertIn('at most', smoke.stderr)


if __name__ == '__main__':
    unittest.main()
