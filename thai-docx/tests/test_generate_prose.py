"""S06: producing a Thai prose+table document through the engine core (math-free)
passes the unified QA gate — including prose that contains numeric relations
(`≥`, `<`), which must NOT be treated as fused-OMML defects (scrutiny F2 / CHG-001).
"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import engine


def _build_prose_table_doc(path: Path) -> Path:
    # thai-docx builds in the prose font profile (DEC-010): uniform TH Sarabun New 16.
    with engine.font_profile("prose"):
        doc = engine.builder.new_document()
        engine.builder.add_heading(doc, "รายงานสรุปผลการเรียน ภาคเรียนที่ 1")
        engine.builder.add_paragraph(doc, [{"type": "text",
            "text": "เกณฑ์: นักเรียนที่ได้คะแนน ≥ 80 ได้เกรด 4 ส่วนผู้ที่ได้ < 50 ต้องสอบซ่อม"}])
        engine.builder.add_table(doc, [
            [[{"type": "text", "text": "ที่"}], [{"type": "text", "text": "ชื่อ-สกุล"}],
             [{"type": "text", "text": "คะแนน"}], [{"type": "text", "text": "เกรด"}]],
            [[{"type": "text", "text": "1"}], [{"type": "text", "text": "สมชาย ใจดี"}],
             [{"type": "text", "text": "85"}], [{"type": "text", "text": "4"}]],
        ], widths=[1.0, 3.5, 1.5, 1.0])
        return engine.builder.save_docx(doc, path)


class GenerateProseTests(unittest.TestCase):
    def test_prose_and_table_document_passes_qa(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = _build_prose_table_doc(Path(tmp) / "prose.docx")
            self.assertTrue(Path(path).exists())
            result = engine.audit_prose(path)
        self.assertEqual(result["verdict"], "PASS",
                         msg="failures:\n" + "\n".join(result.get("failures", [])))

    def test_prose_profile_docdefaults_are_uniform_sarabun_16(self) -> None:
        # DEC-010: no-math docs are TH Sarabun New 16 in every slot (Latin and Complex).
        import zipfile
        from xml.etree import ElementTree as ET
        NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        with tempfile.TemporaryDirectory() as tmp:
            path = _build_prose_table_doc(Path(tmp) / "prose.docx")
            with zipfile.ZipFile(path) as z:
                styles = ET.fromstring(z.read("word/styles.xml"))
        rpr = styles.find("w:docDefaults/w:rPrDefault/w:rPr", NS)
        fonts = rpr.find("w:rFonts", NS)
        self.assertEqual(fonts.get(f"{{{NS['w']}}}ascii"), "TH Sarabun New")
        self.assertEqual(fonts.get(f"{{{NS['w']}}}hAnsi"), "TH Sarabun New")
        self.assertEqual(fonts.get(f"{{{NS['w']}}}cs"), "TH Sarabun New")
        self.assertEqual(rpr.find("w:sz", NS).get(f"{{{NS['w']}}}val"), "32")    # 16pt Latin
        self.assertEqual(rpr.find("w:szCs", NS).get(f"{{{NS['w']}}}val"), "32")  # 16pt Complex

    def test_prose_relations_are_not_flagged_and_scan_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = _build_prose_table_doc(Path(tmp) / "prose.docx")
            result = engine.audit_prose(path)
        fused = [f for f in result.get("failures", []) if "fused into one run" in f]
        self.assertEqual(fused, [], msg="prose relation wrongly flagged as fused OMML")
        ids = {c["id"] for c in result["checks"]}
        self.assertNotIn("math-in-plain-text", ids)

    def test_audit_prose_warns_on_tab_aligned_signature_lines(self) -> None:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Cm

        with tempfile.TemporaryDirectory() as tmp:
            # 1. Tab-aligned signature lines trigger REVIEW warning
            bad = Path(tmp) / "sig-tab.docx"
            with engine.font_profile("prose"):
                doc = engine.builder.new_document()
                p1 = doc.add_paragraph()
                r1 = p1.add_run()
                r1.add_tab()
                r1.add_text("(นางสาวทดสอบ ระบบ)")
                p2 = doc.add_paragraph()
                r2 = p2.add_run()
                r2.add_tab()
                r2.add_text("ตำแหน่ง ครูชำนาญการ")
                engine.builder.save_docx(doc, bad)
            res_bad = engine.audit_prose(bad)
            sig_chk = next(c for c in res_bad["checks"] if c["id"] == "signature-tab-alignment")
            self.assertEqual(sig_chk["status"], "REVIEW")
            self.assertEqual(sig_chk["metrics"]["warning_count"], 2)
            self.assertTrue(res_bad["needs_word_review"])
            self.assertTrue(any("signature line" in item for item in res_bad["review_items"]))

            # 2. Properly centered + indented signature lines pass cleanly
            good = Path(tmp) / "sig-centered.docx"
            with engine.font_profile("prose"):
                doc = engine.builder.new_document()
                for line in ("(นางสาวทดสอบ ระบบ)", "ตำแหน่ง ครูชำนาญการ"):
                    p = doc.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p.paragraph_format.left_indent = Cm(7.5)
                    p.add_run(line)
                engine.builder.save_docx(doc, good)
            res_good = engine.audit_prose(good)
            sig_chk_good = next(c for c in res_good["checks"] if c["id"] == "signature-tab-alignment")
            self.assertEqual(sig_chk_good["status"], "PASS")
            self.assertEqual(sig_chk_good["metrics"]["warning_count"], 0)


if __name__ == "__main__":
    unittest.main()
