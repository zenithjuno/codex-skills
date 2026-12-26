"""Regression tests for scripts/fix-thai-font (needs python-docx).

Run: python3 -m unittest discover -s tests
"""
import re
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from docx import Document

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fix-thai-font"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
WPS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def run(*args):
    return subprocess.run(["bash", str(SCRIPT), *map(str, args)], capture_output=True, text=True)


def root_tag(xml):
    return re.search(r"<[A-Za-z_][^>]*>", xml).group(0)


def rewrite(path, part, edit):
    """Replace one part's text in a docx."""
    with zipfile.ZipFile(path) as z:
        parts = [(n, z.read(n)) for n in z.namelist()]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts:
            z.writestr(name, edit(data.decode()).encode() if name == part else data)


class FixThaiFontTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ทดสอบ.docx"
        doc = Document()
        doc.add_heading("หัวข้อภาษาไทย", 1)
        doc.add_paragraph("ข้อความภาษาไทย & English")
        doc.sections[0].header.paragraphs[0].text = "หัวกระดาษ"
        doc.save(self.path)

    def part(self, name):
        with zipfile.ZipFile(self.path) as z:
            return z.read(name).decode()

    def test_every_part_keeps_its_root_namespaces(self):
        with zipfile.ZipFile(self.path) as z:
            before = {n: z.read(n).decode() for n in z.namelist() if n.endswith(".xml")}
        result = run("-i", "--no-backup", self.path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Ignorable="w14"', before["word/styles.xml"])
        for name, xml in before.items():
            want = set(re.findall(r'xmlns:\w+="[^"]+"', root_tag(xml)))
            got = set(re.findall(r'xmlns:\w+="[^"]+"', root_tag(self.part(name))))
            self.assertLessEqual(want, got, name)
        self.assertIn("ข้อความภาษาไทย &amp; English", self.part("word/document.xml"))
        Document(self.path)

    def test_archive_layout(self):
        self.assertEqual(run("-i", "--no-backup", self.path).returncode, 0)
        with zipfile.ZipFile(self.path) as z:
            names = z.namelist()
        self.assertEqual(names[0], "[Content_Types].xml")
        self.assertEqual([n for n in names if n.endswith("/")], [])
        self.assertEqual(len(names), len(set(names)))

    def test_prefix_declared_below_root_survives(self):
        """mc:Choice Requires="wps" names a prefix declared on that element."""
        choice = (f'<w:r><mc:AlternateContent xmlns:mc="{MC}"><mc:Choice xmlns:wps="{WPS}" Requires="wps">'
                  "<w:drawing><wps:wsp/></w:drawing></mc:Choice></mc:AlternateContent></w:r>")
        rewrite(self.path, "word/document.xml", lambda x: x.replace("</w:p>", choice + "</w:p>", 1))
        result = run("-i", "--no-backup", self.path)
        self.assertEqual(result.returncode, 0, result.stderr)
        xml = self.part("word/document.xml")
        self.assertIn(f'xmlns:wps="{WPS}"', xml)
        self.assertIn("<wps:wsp", xml)

    def test_undeclared_ignorable_prefix_fails_and_leaves_file_alone(self):
        rewrite(self.path, "word/styles.xml", lambda x: x.replace(f' xmlns:w14="{W14}"', ""))
        before = self.path.read_bytes()
        for args in (("--check",), ("-i", "--no-backup")):
            result = run(*args, self.path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("undeclared prefix 'w14'", result.stderr)
        self.assertEqual(self.path.read_bytes(), before)

    def test_replaces_thsarabunit9_cs_while_preserving_western_latin(self):
        doc = Document(self.path)
        p = doc.add_paragraph()
        r = p.add_run("ทดสอบฟอนต์")
        rpr = r._r.get_or_add_rPr()
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        rf = OxmlElement("w:rFonts")
        rf.set(qn("w:ascii"), "Cambria")
        rf.set(qn("w:hAnsi"), "Cambria")
        rf.set(qn("w:cs"), "TH SarabunIT๙")
        rpr.append(rf)
        doc.save(self.path)

        chk = run("--check", self.path)
        self.assertNotEqual(chk.returncode, 0)
        self.assertIn("TH SarabunIT", chk.stderr)

        res = run("-i", "--no-backup", self.path)
        self.assertEqual(res.returncode, 0, res.stderr)
        xml = self.part("word/document.xml")
        self.assertIn('w:ascii="Cambria"', xml)
        self.assertIn('w:cs="TH Sarabun New"', xml)
        self.assertNotIn("SarabunIT", xml)

    def test_strips_embedded_odttf_fonts_and_fails_check_before_repair(self):
        ft_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:fonts xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<w:font w:name="TH SarabunIT๙">'
            '<w:embedRegular r:id="rId1" w:fontKey="{00000000-0000-0000-0000-000000000001}"/>'
            '</w:font></w:fonts>'
        )
        ft_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/font" '
            'Target="fonts/font1.odttf"/>'
            '</Relationships>'
        )
        with zipfile.ZipFile(self.path) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        parts["word/fontTable.xml"] = ft_xml.encode("utf-8")
        parts["word/_rels/fontTable.xml.rels"] = ft_rels.encode("utf-8")
        parts["word/fonts/font1.odttf"] = b"FAKEODTTFDATA"
        parts["word/settings.xml"] = parts["word/settings.xml"].decode().replace(
            "</w:settings>", "<w:embedTrueTypeFonts/><w:saveSubsetFonts/></w:settings>"
        ).encode("utf-8")
        parts["[Content_Types].xml"] = parts["[Content_Types].xml"].decode().replace(
            "</Types>",
            '<Default Extension="odttf" ContentType="application/vnd.openxmlformats-officedocument.obfuscatedFont"/></Types>'
        ).encode("utf-8")
        with zipfile.ZipFile(self.path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in parts.items():
                z.writestr(name, data)

        chk = run("--check", self.path)
        self.assertNotEqual(chk.returncode, 0)
        self.assertIn("embedded font", chk.stderr)

        res = run("-i", "--no-backup", self.path)
        self.assertEqual(res.returncode, 0, res.stderr)

        with zipfile.ZipFile(self.path) as z:
            names = z.namelist()
            self.assertFalse(any(n.startswith("word/fonts/") for n in names))
            self.assertNotIn("word/_rels/fontTable.xml.rels", names)
            self.assertNotIn("embedRegular", z.read("word/fontTable.xml").decode())
            self.assertNotIn("embedTrueTypeFonts", z.read("word/settings.xml").decode())
            self.assertNotIn("odttf", z.read("[Content_Types].xml").decode())

        chk_after = run("--check", self.path)
        self.assertEqual(chk_after.returncode, 0, chk_after.stderr)
        Document(self.path)


if __name__ == "__main__":
    unittest.main()
