"""Unit and integration tests for openthai-nlp-local."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS_DIR))

import loaders  # noqa: E402


def run_cli(*args, stdin_text=None):
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / 'nlp_tool.py'), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=True,
    )


def make_page(number, lines, dropped=None):
    return {
        'page': number,
        'text': '\n'.join(t for t in lines),
        'lines': [
            {'text': t, 'confidence': 0.98, 'row': i, 'box': [[10, i * 30], [300, i * 30], [300, i * 30 + 25], [10, i * 30 + 25]]}
            for i, t in enumerate(lines)
        ],
        'dropped': [
            {'text': t, 'confidence': 0.45, 'row': len(lines) + i, 'box': [[10, 200], [300, 200], [300, 220], [10, 220]], 'reason': 'low_confidence'}
            for i, t in enumerate(dropped or [])
        ],
        'method': 'ocr',
        'ink_fraction': 0.12,
    }


def make_minimal_docx(path: Path, paragraphs, table_rows=None):
    w_ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    body_parts = []
    for p in paragraphs:
        body_parts.append(f'<w:p><w:r><w:t>{p}</w:t></w:r></w:p>')
    if table_rows:
        trs = []
        for row in table_rows:
            tcs = ''.join(f'<w:tc><w:p><w:r><w:t>{cell}</w:t></w:r></w:p></w:tc>' for cell in row)
            trs.append(f'<w:tr>{tcs}</w:tr>')
        body_parts.append(f'<w:tbl>{"".join(trs)}</w:tbl>')
    doc_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{w_ns}"><w:body>{"".join(body_parts)}</w:body></w:document>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr('[Content_Types].xml', content_types)
        zf.writestr('word/document.xml', doc_xml)


class TestOpenThaiNLPLocal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _build_ocr_cache(self):
        cache = self.root / 'ocr-cache'
        cache.mkdir()
        p1 = make_page(
            1,
            [
                'นายสมชาย ใจดี ผู้อำนวยการโรงเรียนสาธิตเชียงใหม่',
                'เปิดเผยว่าสำนักงานคณะกรรมการการศึกษาขั้นพื้นฐานอนุมัติงบประมาณ 250,000 บาท',
            ],
            dropped=['หมายเหตุ: ใช้อบรมครูวันที่ 15 มกราคม 2570'],
        )
        p2 = make_page(
            2,
            [
                'กิจกรรมจัดขึ้นที่ รร.สาธิตเชียงใหม่ จังหวัดเชียงใหม่',
                'ผู้ประสานงานคือ นางสาววิภา สุขสันต์ โทร 081-234-5678',
            ],
        )
        p1_hash = loaders.digest(p1)
        p2_hash = loaders.digest(p2)
        loaders.atomic_json(cache / 'manifest.json', {
            'identity': {'model': 'OpenThai2.2-OCR-Text', 'dpi': 200},
            'total_pages': 2,
        })
        loaders.atomic_json(cache / 'page-0001.json', p1)
        loaders.atomic_json(cache / 'page-0002.json', p2)
        # Page 1 has a valid review correcting L2 and recovering D1; Page 2 has a stale review.
        reviews = [
            {
                'task': 'p1-valid',
                'page': 1,
                'result_hash': p1_hash,
                'scope': 'full_page',
                'verdict': 'corrected',
                'evidence': 'Checked against page 1 image',
                'corrections': [
                    {
                        'line': 'L2',
                        'before': 'เปิดเผยว่าสำนักงานคณะกรรมการการศึกษาขั้นพื้นฐานอนุมัติงบประมาณ 250,000 บาท',
                        'after': 'เปิดเผยว่าสำนักงานคณะกรรมการการศึกษาขั้นพื้นฐานอนุมัติงบประมาณ 350,000 บาท',
                    },
                    {
                        'line': 'D1',
                        'before': 'หมายเหตุ: ใช้อบรมครูวันที่ 15 มกราคม 2570',
                        'after': 'หมายเหตุ: ใช้อบรมครูวันที่ 15 มกราคม 2570 ที่ห้องประชุมใหญ่',
                    },
                ],
            },
            {
                'task': 'p2-stale',
                'page': 2,
                'result_hash': 'stale-hash-mismatch',
                'scope': 'full_page',
                'verdict': 'corrected',
                'evidence': 'Stale review must be ignored',
                'corrections': [
                    {
                        'line': 'L1',
                        'before': 'กิจกรรมจัดขึ้นที่ รร.สาธิตเชียงใหม่ จังหวัดเชียงใหม่',
                        'after': 'ข้อความปลอมที่ไม่ควรถูกนำมาใช้',
                    },
                ],
            },
        ]
        loaders.atomic_json(cache / 'reviews.json', reviews)
        return cache, p1, p2, p2_hash

    def test_ocr_cache_compatibility_citations_and_stale_rebuild(self):
        cache, p1, p2, p2_hash = self._build_ocr_cache()
        watched = ['manifest.json', 'page-0001.json', 'page-0002.json', 'reviews.json']
        before_bytes = {name: (cache / name).read_bytes() for name in watched}

        res1 = run_cli('index', str(cache), '--format', 'json', '--threads', '2')
        idx_out = json.loads(res1.stdout)
        self.assertTrue(idx_out['header']['rebuilt'])
        self.assertEqual(idx_out['header']['units_indexed'], 2)
        self.assertEqual(idx_out['header']['review_summary'], {'full_page': 1, 'unreviewed': 1})

        # Verify OCR cache files were untouched.
        for name in watched:
            self.assertEqual((cache / name).read_bytes(), before_bytes[name])

        # Verify wrapped sentence L1-L2 + recovered D1 + stale p2 review ignored.
        idx_json = json.loads((cache / 'nlp-index' / 'index.json').read_text(encoding='utf-8'))
        p1_texts = [s for s in idx_json['sentences'] if s['page'] == 1]
        joined_p1 = ' '.join(s['text'] for s in p1_texts)
        self.assertIn('350,000 บาท', joined_p1)
        self.assertIn('ที่ห้องประชุมใหญ่', joined_p1)
        self.assertTrue(any(s['line_range'] == 'L1-L2' for s in p1_texts))

        p2_texts = ' '.join(s['text'] for s in idx_json['sentences'] if s['page'] == 2)
        self.assertNotIn('ข้อความปลอม', p2_texts)
        self.assertIn('นางสาววิภา สุขสันต์', p2_texts)

        # Second call hits cached index without rebuilding.
        res2 = run_cli('index', str(cache), '--format', 'json')
        self.assertFalse(json.loads(res2.stdout)['header']['rebuilt'])

        # Updating reviews.json triggers automatic rebuild.
        reviews = json.loads((cache / 'reviews.json').read_text(encoding='utf-8'))
        reviews.append({
            'task': 'p2-valid',
            'page': 2,
            'result_hash': p2_hash,
            'scope': 'task_relevant_region',
            'verdict': 'matched',
            'evidence': 'Verified page 2',
            'corrections': [],
        })
        loaders.atomic_json(cache / 'reviews.json', reviews)
        res3 = run_cli('index', str(cache), '--format', 'json')
        out3 = json.loads(res3.stdout)
        self.assertTrue(out3['header']['rebuilt'])
        self.assertEqual(out3['header']['review_summary'], {'full_page': 1, 'task_relevant_region': 1})

    def test_search_thai_digits_entity_pagination_and_budget(self):
        cache, _, _, _ = self._build_ocr_cache()

        # Thai digits ๒๕๗๐ match Arabic 2570 in corrected D1 line.
        res = run_cli('search', str(cache), '--query', 'อบรมครูปี ๒๕๗๐', '--format', 'json')
        data = json.loads(res.stdout)
        self.assertGreaterEqual(data['header']['selected_hits'], 1)
        self.assertIn('2570', data['hits'][0]['text'])

        # Entity-type search without query text.
        res_money = run_cli('search', str(cache), '--entity-type', 'MONEY', '--format', 'json')
        data_money = json.loads(res_money.stdout)
        self.assertGreaterEqual(data_money['header']['selected_hits'], 1)
        self.assertIn('350,000 บาท', data_money['hits'][0]['text'])

        # Pagination + budget cap.
        res_p1 = run_cli('search', str(cache), '--query', 'เชียงใหม่', '--context-sents', '0', '--budget-chars', '220', '--format', 'json')
        d1 = json.loads(res_p1.stdout)
        self.assertLessEqual(d1['header']['content_characters'], 220)
        if d1['header']['remaining'] > 0:
            res_p2 = run_cli(
                'search', str(cache), '--query', 'เชียงใหม่', '--context-sents', '0',
                '--offset', str(d1['header']['next_offset']), '--budget-chars', '500', '--format', 'json',
            )
            d2 = json.loads(res_p2.stdout)
            self.assertEqual(d2['header']['offset'], d1['header']['next_offset'])

    def test_entities_and_variant_detection(self):
        cache, _, _, _ = self._build_ocr_cache()
        res = run_cli('entities', str(cache), '--type', 'ORGANIZATION,FACILITY,PERSON', '--format', 'json')
        data = json.loads(res.stdout)
        self.assertIn('ORGANIZATION', data['entities'])
        self.assertIn('PERSON', data['entities'])
        # Should flag โรงเรียนสาธิตเชียงใหม่ vs รร.สาธิตเชียงใหม่ as a variant cluster.
        org_variants = [v for v in data['variants'] if 'ORGANIZATION' in v['label'] or 'FACILITY' in v['label']]
        self.assertTrue(org_variants, f"Expected variant cluster in {data['variants']}")
        texts = {item['text'] for item in org_variants[0]['variants']}
        self.assertTrue(any('โรงเรียนสาธิตเชียงใหม่' in t for t in texts))
        self.assertTrue(any('รร.สาธิตเชียงใหม่' in t for t in texts))

    def test_docx_and_markdown_loaders(self):
        docx_path = self.root / 'plan.docx'
        make_minimal_docx(
            docx_path,
            ['โครงการพัฒนาครูคณิตศาสตร์ โรงเรียนสาธิตเชียงใหม่'],
            table_rows=[['รายการ', 'งบประมาณ'], ['ค่าวิทยากร', '45,000 บาท']],
        )
        res_docx = run_cli('search', str(docx_path), '--entity-type', 'MONEY', '--format', 'json')
        d_docx = json.loads(res_docx.stdout)
        self.assertEqual(d_docx['header']['source_type'], 'docx')
        self.assertEqual(d_docx['hits'][0]['ref'], '[plan.docx T1R2]')

        md_path = self.root / 'notes.md'
        md_path.write_text('# บทที่ 1\nนายสมชาย ใจดี สอนวิชาคณิตศาสตร์\n\n# บทที่ 2\nงบประมาณ 12,000 บาท\n', encoding='utf-8')
        res_md = run_cli('index', str(md_path), '--format', 'json')
        d_md = json.loads(res_md.stdout)
        self.assertEqual(d_md['header']['source_type'], 'markdown')
        self.assertEqual(d_md['header']['units_indexed'], 2)

    def test_redact_no_pii_stdout_and_roundtrip_restore(self):
        src = self.root / 'sensitive.txt'
        original = (
            'ผู้ประสานงาน: นายสมชาย ใจดี เลขบัตร 1-2345-67890-12-3\n'
            'โทร 081-234-5678 อีเมล somchai@example.ac.th\n'
            'ติดต่อ นายสมชาย ใจดี ได้ในวันเวลาราชการ\n'
        )
        src.write_text(original, encoding='utf-8')
        redacted_file = self.root / 'safe.txt'
        map_file = self.root / 'safe.map.json'

        res = run_cli(
            'redact', str(src), '--out', str(redacted_file), '--map-out', str(map_file),
            '--labels', 'PERSON,PHONE,EMAIL,THAI_ID',
        )
        summary = json.loads(res.stdout)
        self.assertEqual(summary['mode'], 'redact')
        self.assertGreaterEqual(summary['total_replacements'], 4)
        # Stdout must NEVER leak raw PII.
        for secret in ('สมชาย', '1-2345-67890-12-3', '081-234-5678', 'somchai@example.ac.th'):
            self.assertNotIn(secret, res.stdout)

        redacted_text = redacted_file.read_text(encoding='utf-8')
        self.assertIn('[PERSON_01]', redacted_text)
        self.assertIn('[THAI_ID_01]', redacted_text)
        self.assertIn('[PHONE_01]', redacted_text)
        self.assertIn('[EMAIL_01]', redacted_text)
        self.assertNotIn('สมชาย', redacted_text)
        self.assertNotIn('081-234-5678', redacted_text)

        restored_file = self.root / 'restored.txt'
        run_cli('redact', str(redacted_file), '--restore', '--map-out', str(map_file), '--out', str(restored_file))
        self.assertEqual(restored_file.read_text(encoding='utf-8'), original)

    def test_check_prose_flags_and_long_glossary_without_warnings(self):
        exam = self.root / 'exam.md'
        long_sent = 'นักเรียนคำนวณ' + 'ค่าเฉลี่ยเลขคณิตและค่าเบี่ยงเบนมาตรฐานจากฟังก์ชันเอกซ์โพเนนเชียล' * 4
        exam.write_text(f'# โจทย์คณิตศาสตร์\n{long_sent}\n', encoding='utf-8')

        res = run_cli(
            'check-prose', str(exam),
            '--max-sent-words', '20', '--max-para-chars', '120',
            '--user-words', 'ค่าเฉลี่ยเลขคณิต,ค่าเบี่ยงเบนมาตรฐาน,ฟังก์ชันเอกซ์โพเนนเชียล,เมทริกซ์ผกผัน',
            '--format', 'json',
        )
        # Must filter >16 char user_words internally so NLPCore emits no UserWarning.
        self.assertNotIn('UserWarning', res.stderr)
        data = json.loads(res.stdout)
        self.assertGreaterEqual(data['stats']['flagged_long_sentences'], 1)
        self.assertGreaterEqual(data['stats']['flagged_long_paragraphs'], 1)
        self.assertEqual(data['stats']['glossary_hits']['ค่าเบี่ยงเบนมาตรฐาน'], 4)
        self.assertEqual(data['stats']['glossary_hits']['ฟังก์ชันเอกซ์โพเนนเชียล'], 4)

    def test_slide_block_splitting_and_bilingual_spacing(self):
        cache = self.root / 'slide-cache'
        cache.mkdir()
        # Simulate real PowerPoint slide: large title, vertical gap to speaker, bullet list + wrapped lines.
        page1 = {
            'page': 1,
            'text': 'ignored',
            'lines': [
                {'text': 'บทที่ 5', 'confidence': 0.99, 'row': 0, 'box': [[100, 100], [300, 100], [300, 220], [100, 220]]},
                {'text': 'พยาธิสรีรวิทยา', 'confidence': 0.99, 'row': 1, 'box': [[100, 240], [500, 240], [500, 360], [100, 360]]},
                {'text': 'อ.ดร.เมธิณี อินทรเทศ', 'confidence': 0.99, 'row': 2, 'box': [[100, 520], [500, 520], [500, 575], [100, 575]]},
                {'text': '– การศึกษาโรคจากเลือด', 'confidence': 0.99, 'row': 3, 'box': [[100, 620], [600, 620], [600, 680], [100, 680]]},
                {'text': 'และเม็ดเลือดในร่างกาย', 'confidence': 0.99, 'row': 4, 'box': [[100, 690], [600, 690], [600, 750], [100, 750]]},
                {'text': '๑ระบบประสาทส่วนกลาง', 'confidence': 0.99, 'row': 5, 'box': [[100, 780], [600, 780], [600, 840], [100, 840]]},
            ],
            'dropped': [],
            'method': 'ocr',
            'ink_fraction': 0.1,
        }
        loaders.atomic_json(cache / 'manifest.json', {'identity': {'model': 'test'}, 'total_pages': 1})
        loaders.atomic_json(cache / 'page-0001.json', page1)

        run_cli('index', str(cache), '--format', 'json')
        idx_json = json.loads((cache / 'nlp-index' / 'index.json').read_text(encoding='utf-8'))
        texts = [s['text'] for s in idx_json['sentences']]
        self.assertIn('บทที่ 5 พยาธิสรีรวิทยา', texts)
        self.assertIn('อ.ดร.เมธิณี อินทรเทศ', texts)
        # Wrapped bullet L4-L5 joins cleanly without gluing to L3 or L6.
        bullet = next(s for s in idx_json['sentences'] if 'การศึกษาโรคจากเลือด' in s['text'])
        self.assertEqual(bullet['line_range'], 'L4-L5')
        self.assertIn('และเม็ดเลือดในร่างกาย', bullet['text'])
        self.assertNotIn('๑ระบบประสาท', bullet['text'])

    def test_long_query_and_bigram_cohesion(self):
        cache = self.root / 'query-cache'
        cache.mkdir()
        p1 = make_page(1, ['บทที่ 1 ความหมายทั่วไปของโรคและอาการในทางคลินิก'])
        p2 = make_page(2, ['พยาธิวิทยาคลินิก', '– การศึกษาโรคจากเลือด ปัสสาวะ และของเหลวในร่างกายผู้ป่วย'])
        loaders.atomic_json(cache / 'manifest.json', {'identity': {'model': 'test'}, 'total_pages': 2})
        loaders.atomic_json(cache / 'page-0001.json', p1)
        loaders.atomic_json(cache / 'page-0002.json', p2)

        res = run_cli('search', str(cache), '--query', 'ความหมายของพยาธิวิทยาคลินิกคืออะไร', '--format', 'json')
        data = json.loads(res.stdout)
        # unit='long' keeps ความหมาย intact instead of splitting ความ + หมาย.
        self.assertIn('ความหมาย', data['header']['query_tokens'])
        self.assertNotIn('หมาย', data['header']['query_tokens'])
        # Cohesive bigram พยาธิวิทยาคลินิก ranks Page 2 #1.
        self.assertEqual(data['hits'][0]['page'], 2)

    def test_multi_cache_collection_index_search_entities(self):
        col = self.root / 'collection'
        ch01 = col / 'ch01'
        ch02 = col / 'ch02'
        empty_check = col / 'ch01_check'
        ch01.mkdir(parents=True)
        ch02.mkdir(parents=True)
        empty_check.mkdir(parents=True)

        loaders.atomic_json(ch01 / 'manifest.json', {'identity': {'model': 'test'}, 'total_pages': 1})
        loaders.atomic_json(ch01 / 'page-0001.json', make_page(1, ['มหาวิทยาลัยนเรศวร จัดอบรมพยาธิวิทยาทั่วไป']))
        loaders.atomic_json(ch02 / 'manifest.json', {'identity': {'model': 'test'}, 'total_pages': 1})
        loaders.atomic_json(ch02 / 'page-0001.json', make_page(1, ['รร.สาธิตเชียงใหม่ และ ม.นเรศวร ร่วมวิจัยระบบประสาท']))

        out_dir = self.root / 'col-index'
        res_idx = run_cli('index', str(col), '--out', str(out_dir), '--format', 'json')
        d_idx = json.loads(res_idx.stdout)
        self.assertEqual(d_idx['header']['source_type'], 'collection')
        self.assertEqual(d_idx['header']['sources_indexed'], 2)
        self.assertIn('ch01_check', d_idx['header']['skipped_subdirs'])

        res_srch = run_cli('search', str(col), '--out', str(out_dir), '--query', 'วิจัยระบบประสาท', '--format', 'json')
        d_srch = json.loads(res_srch.stdout)
        self.assertEqual(d_srch['header']['source_type'], 'collection')
        self.assertTrue(d_srch['hits'][0]['ref'].startswith('[ch02 · Page 1'))

        res_ent = run_cli('entities', str(col), '--out', str(out_dir), '--format', 'json')
        d_ent = json.loads(res_ent.stdout)
        self.assertEqual(d_ent['header']['sources_indexed'], 2)
        self.assertIn('ORGANIZATION', d_ent['entities'])


if __name__ == '__main__':
    unittest.main()
