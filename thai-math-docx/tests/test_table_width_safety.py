#!/usr/bin/env python3
"""Regression tests for add_table Length/Cm unit safety and QA tblW overflow checks."""

from __future__ import annotations

import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm  # noqa: E402
from thai_math_docx_builder import add_table, new_document, save_docx  # noqa: E402
from thai_math_docx_qa import audit_docx, normalize_contract  # noqa: E402


class TableWidthSafetyTests(unittest.TestCase):
    def test_add_table_accepts_cm_length_without_emu_overflow(self) -> None:
        doc = new_document()
        add_table(
            doc,
            rows=[
                [[{"type": "text", "text": "ยอดขาย"}], [{"type": "text", "text": "10,000"}]],
            ],
            widths=[Cm(2.75), Cm(1.55)],
        )
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cm-table.docx"
            save_docx(doc, out)
            with zipfile.ZipFile(out) as archive:
                root = ET.fromstring(archive.read("word/document.xml"))
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            tbl_w = int(root.find(".//w:tbl/w:tblPr/w:tblW", ns).attrib[qn("w:w")])
            # 4.30 cm ≈ 2438 dxa (must never explode to billions of twips)
            self.assertGreater(tbl_w, 2300)
            self.assertLess(tbl_w, 2600)

    def test_add_table_rejects_absurd_float_width(self) -> None:
        doc = new_document()
        with self.assertRaises(ValueError):
            add_table(
                doc,
                rows=[[[{"type": "text", "text": "ก"}]]],
                widths=[990000.0],
            )

    def test_qa_flags_oversized_tblw_dxa(self) -> None:
        doc = new_document()
        tbl = add_table(
            doc,
            rows=[[[{"type": "text", "text": "ก"}]]],
            widths=[2.0],
        )
        # Simulate the corrupted 32-bit overflow width that LibreOffice clamps but Word rejects
        tbl._tbl.tblPr.find(qn("w:tblW")).set(qn("w:w"), "4536000000")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "overflow-table.docx"
            save_docx(doc, out)
            contract = normalize_contract(
                {
                    "schema_version": "1.0.0",
                    "source_mode": "generated",
                    "layout": {"mode": "custom-template"},
                    "media": {"mode": "none"},
                    "math": {"mode": "omml-only", "required": False},
                }
            )
            report = audit_docx(out, contract)
            self.assertEqual(report["verdict"], "FAIL")
            self.assertTrue(
                any("exceeds max safe page width" in msg for msg in report["failures"]),
                f"expected max safe page width failure, got {report['failures']}",
            )


if __name__ == "__main__":
    unittest.main()
