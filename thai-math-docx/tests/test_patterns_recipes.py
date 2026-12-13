from __future__ import annotations

import base64
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

from docx import Document
from docx.oxml.ns import qn


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import thai_math_docx_patterns as patterns
import thai_math_docx_recipes as recipes


PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZSpMAAAAASUVORK5CYII="
)


def table_text(document) -> str:
    return "\n".join(
        paragraph.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
        for paragraph in cell.paragraphs
    )


class MaterialPatternTests(unittest.TestCase):
    def test_synthetic_division_uses_editable_math_and_traditional_borders(self) -> None:
        document = Document()
        table = patterns.add_synthetic_division(
            document,
            root="2",
            coefficients=["1", "0", "−19", "−6", "72"],
            products=["2", "4", "−30", "−72"],
            results=["1", "2", "−15", "−36", "0"],
        )

        self.assertEqual(3, len(table.rows))
        self.assertEqual(6, len(table.columns))
        self.assertEqual(15, table._tbl.xml.count("<m:oMath"))

        def border_value(row: int, column: int, edge: str) -> str | None:
            node = table.cell(row, column)._tc.find(
                f"./w:tcPr/w:tcBorders/w:{edge}",
                {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"},
            )
            return None if node is None else node.get(qn("w:val"))

        self.assertEqual("single", border_value(0, 0, "right"))
        self.assertEqual("single", border_value(1, 0, "right"))
        self.assertEqual("nil", border_value(2, 0, "right"))
        self.assertTrue(all(border_value(2, column, "top") == "single" for column in range(1, 6)))
        self.assertEqual("nil", border_value(1, 1, "top"))
        self.assertTrue(all(row._tr.find("./w:trPr/w:cantSplit", {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}) is not None for row in table.rows))
        self.assertTrue(all(cell.paragraphs[0].paragraph_format.keep_with_next is True for row in table.rows[:2] for cell in row.cells))

    def test_synthetic_division_aligns_products_after_the_brought_down_value(self) -> None:
        document = Document()
        table = patterns.add_synthetic_division(
            document,
            root="−3",
            coefficients=["1", "2", "−15", "−36"],
            products=["−3", "3", "36"],
            results=["1", "−1", "−12", "0"],
            total_width_cm=8.0,
            root_width_cm=1.0,
        )
        self.assertNotIn("<m:oMath", table.cell(1, 1)._tc.xml)
        self.assertIn("−3", table.cell(1, 2)._tc.xml)
        grid = table._tbl.find(qn("w:tblGrid"))
        widths = [int(column.get(qn("w:w"))) for column in grid.findall(qn("w:gridCol"))]
        self.assertEqual(round(1.0 / 2.54 * 1440), widths[0])
        self.assertEqual(round(7.0 / 4 / 2.54 * 1440), widths[1])

    def test_synthetic_division_rejects_inconsistent_rows(self) -> None:
        with self.assertRaisesRegex(ValueError, "products must contain"):
            patterns.add_synthetic_division(
                Document(), root="2", coefficients=["1", "0", "3"], products=["2"], results=["1", "2", "7"]
            )
        with self.assertRaisesRegex(ValueError, "results must contain"):
            patterns.add_synthetic_division(
                Document(), root="2", coefficients=["1", "0", "3"], products=["2", "4"], results=["1", "2"]
            )

    def test_question_grid_is_row_major_and_uses_explicit_two_column_profile(self) -> None:
        document = Document()
        table = patterns.add_question_grid(
            document,
            [
                {"number": 1, "prompt_parts": [{"type": "text", "text": "หนึ่ง"}]},
                {"number": 2, "prompt_parts": [{"type": "text", "text": "สอง"}]},
                {"number": 3, "prompt_parts": [{"type": "text", "text": "สาม"}]},
            ],
            columns=2,
        )
        self.assertEqual("ข้อ 1. หนึ่ง", table.cell(0, 0).text)
        self.assertEqual("ข้อ 2. สอง", table.cell(0, 1).text)
        self.assertEqual("ข้อ 3. สาม", table.cell(1, 0).text)
        self.assertEqual("", table.cell(1, 1).text)
        grid = table._tbl.find(qn("w:tblGrid"))
        self.assertEqual(
            [str(round(8.5 / 2.54 * 1440))] * 2,
            [column.get(qn("w:w")) for column in grid.findall(qn("w:gridCol"))],
        )

    def test_question_grid_fails_visibly_for_unsupported_columns(self) -> None:
        with self.assertRaises(patterns.UnsupportedCapabilityError) as caught:
            patterns.add_question_grid(
                Document(),
                [{"number": 1, "prompt_parts": []}],
                columns=3,
            )
        self.assertEqual("question-grid-columns", caught.exception.capability)
        self.assertEqual(3, caught.exception.candidate["requested_columns"])

    def test_worked_example_keeps_math_editable(self) -> None:
        document = Document()
        patterns.add_worked_example(
            document,
            title="ตัวอย่าง",
            prompt_parts=[{"type": "text", "text": "จงหา "}, {"type": "math", "expr": "x"}],
            steps=[[{"type": "math", "expr": ["x", "=", "1"]}]],
        )
        self.assertIn("ตัวอย่าง", table_text(document))
        self.assertIn("<m:oMath", document.tables[0]._tbl.xml)

    def test_response_area_uses_shared_dotted_line_pattern(self) -> None:
        document = Document()
        paragraphs = patterns.add_response_area(document, label="วิธีทำ", line_count=2, dots=10)
        self.assertEqual(2, len(paragraphs))
        self.assertEqual(["." * 10, "." * 10], [paragraph.text for paragraph in paragraphs])

    def test_png_answer_visual_requires_editable_source_and_inserts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            png = root / "answer.png"
            source = root / "answer.svg"
            png.write_bytes(PNG_1X1)
            source.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
            result = patterns.add_media_block(
                Document(),
                patterns.MediaBlock(png, "png-answer-visual", 3.0, editable_source_path=source),
            )
        self.assertEqual("png-answer-visual", result["media_kind"])
        self.assertTrue(result["needs_qa_review"])

    def test_svg_inserts_native_package_media_without_rasterizing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "diagram.svg"
            source.write_text(
                "<svg xmlns='http://www.w3.org/2000/svg' width='6in' height='1in' viewBox='0 0 600 100'>"
                "<line x1='0' y1='50' x2='600' y2='50' stroke='black'/></svg>",
                encoding="utf-8",
            )
            block = patterns.MediaBlock(source, "svg-editable", 8.0)
            document = Document()
            result = patterns.add_media_block(document, block)
            output = root / "svg.docx"
            document.save(output)
            with zipfile.ZipFile(output) as package:
                media = [name for name in package.namelist() if name.endswith(".svg")]
                self.assertEqual(1, len(media))
                self.assertEqual(source.read_bytes(), package.read(media[0]))
                self.assertIn(b"image/svg+xml", package.read("[Content_Types].xml"))
                self.assertIn(b".svg", package.read("word/_rels/document.xml.rels"))
        self.assertEqual("svg-editable", result["media_kind"])
        self.assertTrue(result["needs_qa_review"])

    def test_svg_expert_hook_remains_available_and_marked(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "diagram.svg"
            source.write_text("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'/>", encoding="utf-8")
            block = patterns.MediaBlock(source, "svg-editable", 8.0)

            extension = patterns.ReviewedExpertExtension(
                name="svg-package-spike",
                review_reference="REV-SVG-001",
                candidate_id="CAND-SVG-001",
                handler=lambda target, request: "inserted-by-reviewed-hook",
            )
            result = patterns.add_media_block(Document(), block, expert_extension=extension)
        self.assertEqual("svg-package-spike", result["expert_extension"])
        self.assertTrue(result["needs_qa_review"])

    def test_equations_inside_media_fail_with_candidate(self) -> None:
        with self.assertRaises(patterns.UnsupportedCapabilityError) as caught:
            patterns.add_media_block(
                Document(),
                patterns.MediaBlock(
                    "answer.png",
                    "png-answer-visual",
                    3.0,
                    editable_source_path="answer.svg",
                    contains_equations=True,
                ),
            )
        self.assertEqual("equation-inside-media", caught.exception.capability)


class FamilyRecipeTests(unittest.TestCase):
    def test_handout_recipe_assembles_shared_patterns(self) -> None:
        document = recipes.build_handout(
            title="พหุนาม",
            introduction_parts=[{"type": "text", "text": "ทบทวนแนวคิด"}],
            worked_examples=[
                {
                    "title": "ตัวอย่าง",
                    "prompt_parts": [{"type": "math", "expr": "x"}],
                    "steps": [[{"type": "math", "expr": ["x", "=", "1"]}]],
                }
            ],
            practice_questions=[
                {"number": 1, "prompt_parts": [{"type": "text", "text": "จงแยกตัวประกอบ"}]}
            ],
        )
        self.assertIn("พหุนาม", "\n".join(paragraph.text for paragraph in document.paragraphs))
        self.assertIn("จงแยกตัวประกอบ", table_text(document))

    def test_exam_recipe_keeps_written_response_area_separate(self) -> None:
        document = recipes.build_exam_paper(
            title="แนวข้อสอบ",
            instruction_parts=[{"type": "text", "text": "เลือกคำตอบ"}],
            objective_questions=[{"number": 1, "prompt_parts": [{"type": "math", "expr": "p"}]}],
            written_questions=[
                {"number": 2, "prompt_parts": [{"type": "text", "text": "แสดงวิธีทำ"}], "response_lines": 2}
            ],
        )
        paragraph_text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        self.assertIn("ข้อ 2. แสดงวิธีทำ", paragraph_text)
        self.assertEqual(2, sum(paragraph.text.startswith(".") for paragraph in document.paragraphs))

    def test_answer_key_recipe_uses_editable_math(self) -> None:
        document = recipes.build_answer_key(
            title="เฉลย",
            answers=[
                {
                    "number": 1,
                    "answer_parts": [{"type": "math", "expr": ["x", "=", "1"]}],
                    "explanation_steps": [[{"type": "text", "text": "แทนค่า"}]],
                }
            ],
        )
        self.assertIn("<m:oMath", document.element.body.xml)
        self.assertIn("แทนค่า", "\n".join(paragraph.text for paragraph in document.paragraphs))

    def test_styled_headings_emit_border_shading_without_floating_shapes(self) -> None:
        document = Document()
        h1 = patterns.add_styled_heading(document, "1. เลขยกกำลัง", kind="section_heading")
        h2 = patterns.add_styled_heading(document, "1.1 สมบัติของเลขยกกำลัง", kind="sub_heading")
        ex = patterns.add_styled_heading(document, "แบบฝึกหัด 1", kind="exercise_banner", page_break_before=True)

        self.assertIn('w:fill="D9EAD3"', h1._p.xml)
        self.assertIn('w:sz="48"', h1._p.xml)
        self.assertIn('w:val="dashed"', h2._p.xml)
        self.assertIn('w:sz="48"', h2._p.xml)
        self.assertTrue(ex.paragraph_format.page_break_before)
        self.assertNotIn("<wp:anchor", document.element.body.xml)

    def test_callout_boxes_support_two_row_and_one_row_presets_with_omml(self) -> None:
        document = Document()
        t_def = patterns.add_callout_box(
            document,
            "definition",
            "บทนิยาม",
            [[{"type": "text", "text": "ให้ "}, {"type": "math", "expr": ["a", "≠", "0"]}]],
        )
        t_cau = patterns.add_callout_box(
            document,
            "caution",
            "ข้อควรระวัง",
            [[{"type": "math", "expr": [{"kind": "sup", "base": "0", "sup": "0"}]}, {"type": "text", "text": " ไม่นิยาม"}]],
        )
        self.assertEqual(2, len(t_def.rows))
        self.assertEqual(1, len(t_cau.rows))
        self.assertIn("<m:oMath", t_def._tbl.xml)
        self.assertIn("<m:oMath", t_cau._tbl.xml)
        self.assertIn("cantSplit", t_def._tbl.xml)
        self.assertIn("cantSplit", t_cau._tbl.xml)
        self.assertIn('w:fill="3B7A57"', t_def._tbl.xml)
        self.assertIn('w:color="D97706"', t_cau._tbl.xml)
        self.assertIn("<wp:inline", t_def._tbl.xml)
        self.assertIn("<wp:inline", t_cau._tbl.xml)
        # Consecutive callout boxes must be separated by a compact <w:p> spacer so Word never auto-merges them
        children = [el.tag.split("}")[-1] for el in document.element.body if el.tag.split("}")[-1] in ("tbl", "p")]
        self.assertEqual(["tbl", "p", "tbl", "p"], children)
        # Opt-out via space_after_pt=0 suppresses the trailing spacer
        doc2 = Document()
        patterns.add_callout_box(doc2, "note", "หมายเหตุ", [[{"type": "text", "text": "ทดสอบ"}]], space_after_pt=0)
        children2 = [el.tag.split("}")[-1] for el in doc2.element.body if el.tag.split("}")[-1] in ("tbl", "p")]
        self.assertEqual(["tbl"], children2)


if __name__ == "__main__":
    unittest.main()
