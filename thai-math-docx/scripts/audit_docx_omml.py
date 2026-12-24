#!/usr/bin/env python3
"""Audit OMML usage in a Thai math DOCX.

Counts editable Word equation structures, reports image elements for
information, and checks Thai text that intentionally appears inside OMML. Thai inside OMML is
allowed only when the math run carries explicit Thai Word run properties.
"""

from __future__ import annotations

import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree as ET


NS = {
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "v": "urn:schemas-microsoft-com:vml",
}
THAI_RE = re.compile(r"[\u0E00-\u0E7F]")
# A coefficient fused to a lowercase variable inside a single upright run is the
# composite-variable-italic bug signature (e.g. "3x","-2y","10n"). A correct
# build always splits these into an upright coefficient + an italic variable, so
# this pattern never appears legitimately. Uppercase is excluded to spare labels
# like "3D". Pure letter-products ("ac") are covered by builder regression tests,
# not here, because they collide with deliberate upright units/labels.
FUSED_COEFF_VAR_RE = re.compile(r"[0-9][a-z\u03b1\u03b2\u03b3\u03b8\u03bc\u03c0\u03c3]")
DOUBLE_STRUCK_GLYPHS = {"ℝ", "ℕ", "ℤ", "ℚ", "ℂ"}
PURE_NUM_OP_RE = re.compile(
    r"^[0-9.,\s+\u2212\-=≈±∓≡≢∼≅<>≤≥≠∈∉⊂⊆∪∩∧∨↔→⇒⇔*×·:!%|∣∘∞⊥∥∠△°∝…⋯]+$"
)
# These glyphs are linear-source notation, not editable equation structures.
# A literal occurrence inside m:t is always a generator/parser regression:
# roots must be m:rad and stacked fractions must be m:f.
LITERAL_STRUCTURAL_GLYPHS = {
    "√": "square root (expected m:rad)",
    "∛": "cube root (expected m:rad with a degree)",
    "⁄": "fraction slash (expected m:f)",
    "{": "opening set brace (expected one paired m:d)",
    "}": "closing set brace (expected one paired m:d)",
}

MATH_TAGS = {
    "oMath": "oMath",
    "f": "fraction",
    "rad": "radical",
    "sSup": "superscript",
    "sSub": "subscript",
    "sSubSup": "subscript_superscript",
    "nary": "nary",
    "bar": "bar",
    "m": "matrix",
    "d": "delimiter",
    "func": "function",
    "limLow": "limit_low",
    "acc": "accent",
}
REPORT_COUNT_KEYS = [
    "oMath",
    "fraction",
    "radical",
    "superscript",
    "subscript",
    "subscript_superscript",
    "nary",
    "bar",
    "matrix",
    "delimiter",
    "function",
    "limit_low",
    "accent",
    "thai_math_run_count",
]


def q(ns_key: str, local: str) -> str:
    return f"{{{NS[ns_key]}}}{local}"


def w_attr(local: str) -> str:
    return q("w", local)


def iter_word_xml(zf: zipfile.ZipFile):
    names = [
        name
        for name in zf.namelist()
        if name.startswith("word/")
        and name.endswith(".xml")
        and (
            name == "word/document.xml"
            or name.startswith("word/header")
            or name.startswith("word/footer")
        )
    ]
    for name in names:
        yield name, ET.fromstring(zf.read(name))


def text_content(element: ET.Element) -> str:
    return "".join(element.itertext())


def has_explicit_thai_math_format(math_run: ET.Element) -> bool:
    w_rpr = math_run.find("w:rPr", NS)
    if w_rpr is None:
        return False

    r_fonts = w_rpr.find("w:rFonts", NS)
    sz = w_rpr.find("w:sz", NS)
    sz_cs = w_rpr.find("w:szCs", NS)
    cs_toggle = w_rpr.find("w:cs", NS)
    lang = w_rpr.find("w:lang", NS)

    return (
        r_fonts is not None
        and r_fonts.get(w_attr("ascii")) == "TH Sarabun New"
        and r_fonts.get(w_attr("hAnsi")) == "TH Sarabun New"
        and r_fonts.get(w_attr("cs")) == "TH Sarabun New"
        and sz is not None
        and sz.get(w_attr("val")) == "32"
        and sz_cs is not None
        and sz_cs.get(w_attr("val")) == "32"
        and cs_toggle is not None
        and lang is not None
        and lang.get(w_attr("bidi")) == "th-TH"
    )


def audit_word_roots(
    word_roots: Iterable[tuple[str, ET.Element]],
    *,
    allow_no_math: bool = False,
) -> dict[str, object]:
    """Return the complete OMML audit for already-parsed Word XML roots."""
    counts: Counter[str] = Counter()
    files_seen: list[str] = []
    unformatted_thai_math: list[tuple[str, str]] = []
    fused_coeff_var: list[tuple[str, str]] = []
    literal_structural_glyphs: list[tuple[str, str, str, str]] = []
    redundant_radicand_delimiters: list[tuple[str, str]] = []
    numerator_unary_minus: list[tuple[str, str]] = []
    math_size_mismatches: list[tuple[str, str, str, str]] = []
    table_thai_font_mismatches: list[tuple[str, str, str]] = []
    missing_double_struck: list[tuple[str, str]] = []
    nor_on_num_or_op: list[tuple[str, str]] = []

    for name, root in word_roots:
        files_seen.append(name)
        for tag, label in MATH_TAGS.items():
            counts[label] += len(root.findall(f".//m:{tag}", NS))

        counts["word_drawing"] += len(root.findall(".//w:drawing", NS))
        counts["word_pict"] += len(root.findall(".//w:pict", NS))
        counts["vml_image"] += len(root.findall(".//v:imagedata", NS))

        fname_runs = {
            id(r)
            for fn in root.findall(".//m:oMath//m:fName", NS)
            for r in fn.findall(".//m:r", NS)
        }
        for math_run in root.findall(".//m:oMath//m:r", NS):
            text = text_content(math_run)
            for glyph, expected in LITERAL_STRUCTURAL_GLYPHS.items():
                if glyph in text:
                    literal_structural_glyphs.append((name, glyph, expected, text.strip()))
            m_rpr = math_run.find("m:rPr", NS)
            is_upright = m_rpr is not None and m_rpr.find("m:nor", NS) is not None
            if is_upright and FUSED_COEFF_VAR_RE.search(text):
                fused_coeff_var.append((name, text.strip()))
            if is_upright and id(math_run) not in fname_runs and text.strip() and PURE_NUM_OP_RE.match(text):
                nor_on_num_or_op.append((name, text.strip()))
            if any(g in text for g in DOUBLE_STRUCK_GLYPHS):
                scr = m_rpr.find("m:scr", NS) if m_rpr is not None else None
                if scr is None or scr.get(q("m", "val")) != "double-struck":
                    missing_double_struck.append((name, text.strip()))
            if not THAI_RE.search(text):
                continue
            counts["thai_math_run_count"] += 1
            if not has_explicit_thai_math_format(math_run):
                unformatted_thai_math.append((name, text.strip()))

        for radical in root.findall(".//m:oMath//m:rad", NS):
            radicand = radical.find("m:e", NS)
            if radicand is not None and len(radicand) == 1 and radicand[0].tag == q("m", "d"):
                redundant_radicand_delimiters.append((name, text_content(radicand[0]).strip()))

        for fraction in root.findall(".//m:oMath//m:f", NS):
            numerator = fraction.find("m:num", NS)
            if numerator is None or not len(numerator):
                continue
            first = numerator[0]
            if first.tag == q("m", "r") and text_content(first).strip() == "−":
                numerator_unary_minus.append((name, text_content(numerator).strip()))

        for omath_el in root.findall(".//m:oMath", NS):
            frac_runs = {
                id(r) for f_el in omath_el.findall(".//m:f", NS)
                for r in f_el.findall(".//m:r", NS)
            }
            for math_run in omath_el.findall(".//m:r", NS):
                text = text_content(math_run)
                if THAI_RE.search(text):
                    continue
                in_frac = id(math_run) in frac_runs
                w_rpr = math_run.find("w:rPr", NS)
                sz = None if w_rpr is None else w_rpr.find("w:sz", NS)
                sz_cs = None if w_rpr is None else w_rpr.find("w:szCs", NS)
                actual_sz = "24" if sz is None else (sz.get(w_attr("val")) or "24")
                actual_cs = "32" if sz_cs is None else (sz_cs.get(w_attr("val")) or "32")
                if actual_cs == "28":
                    expected_sz = "24" if in_frac else "20"
                else:
                    expected_sz = "28" if in_frac else "24"
                if actual_sz != expected_sz:
                    math_size_mismatches.append((name, actual_sz, expected_sz, text_content(omath_el).strip()))
                    break

        for tbl_run in root.findall(".//w:tbl//w:tc//w:p/w:r", NS):
            text = text_content(tbl_run)
            if not THAI_RE.search(text):
                continue
            w_rpr = tbl_run.find("w:rPr", NS)
            if w_rpr is None:
                continue
            r_fonts = w_rpr.find("w:rFonts", NS)
            cs_toggle = w_rpr.find("w:cs", NS)
            lang = w_rpr.find("w:lang", NS)
            reasons: list[str] = []
            if r_fonts is not None and r_fonts.get(w_attr("cs")) != "TH Sarabun New":
                reasons.append(f"w:cs={r_fonts.get(w_attr('cs'))!r}")
            if cs_toggle is None:
                reasons.append("missing <w:cs/>")
            if lang is None or lang.get(w_attr("bidi")) != "th-TH":
                reasons.append("missing w:lang w:bidi='th-TH'")
            if reasons:
                table_thai_font_mismatches.append((name, ", ".join(reasons), text.strip()))

    image_count = counts["word_drawing"] + counts["word_pict"] + counts["vml_image"]
    failures: list[str] = []
    notes: list[str] = []
    if counts["oMath"] == 0 and not allow_no_math:
        failures.append("expected at least one editable OMML m:oMath equation, found 0")
    if image_count:
        notes.append(
            f"found {image_count} drawing/pict/image element(s); image validity is handled by the media QA contract",
        )
    for name, text in unformatted_thai_math:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        failures.append(
            f"{name}: Thai text inside generic/unformatted math run lacks "
            f"explicit Thai math formatting: {snippet!r}",
        )
    for name, text in fused_coeff_var:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        failures.append(
            f"{name}: upright OMML run fuses a coefficient to a variable "
            f"(variables must be italic): {snippet!r}",
        )
    for name, glyph, expected, text in literal_structural_glyphs:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        failures.append(
            f"{name}: literal structural glyph {glyph!r} inside m:t; "
            f"{expected}: {snippet!r}",
        )
    for name, text in redundant_radicand_delimiters:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        failures.append(
            f"{name}: entire radicand is wrapped by a redundant delimiter; "
            f"the radical already owns source scope: {snippet!r}",
        )
    for name, text in numerator_unary_minus:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        failures.append(
            f"{name}: unary minus starts inside fraction numerator; emit the sign "
            f"before the m:f object: {snippet!r}",
        )
    for name, actual_sz, expected_sz, text in math_size_mismatches:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        kind_map = {
            "28": "fraction (14 pt / sz=28)",
            "24": "non-fraction (12 pt / sz=24)",
            "20": "sub-example (10 pt / sz=20)",
        }
        kind = kind_map.get(expected_sz, f"sz={expected_sz}")
        failures.append(
            f"{name}: OMML math size mismatch (got sz={actual_sz}, expected {kind}): {snippet!r}",
        )
    for name, reason, text in table_thai_font_mismatches:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        failures.append(
            f"{name}: Thai run inside table cell lacks Complex Script font routing ({reason}): {snippet!r}",
        )
    for name, text in missing_double_struck:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        failures.append(
            f"{name}: double-struck set symbol lacks <m:scr m:val=\"double-struck\"/> "
            f"(Word downgrades it to single-stroke on save): {snippet!r}",
        )
    for name, text in nor_on_num_or_op:
        snippet = text if len(text) <= 40 else text[:37] + "..."
        failures.append(
            f"{name}: numeric/operator OMML run carries <m:nor/> Normal Text flag "
            f"(causes hidden boxes and broken operator spacing): {snippet!r}",
        )

    metrics = {key: counts[key] for key in REPORT_COUNT_KEYS}
    metrics["image_count"] = image_count
    return {
        "files_checked": files_seen,
        "failures": failures,
        "notes": notes,
        "metrics": metrics,
        "unformatted_thai_math": [f"{name}: {text!r}" for name, text in unformatted_thai_math],
    }


def audit_docx(docx_path: Path, *, allow_no_math: bool = False) -> dict[str, object]:
    """Run the complete OMML audit against one DOCX package."""
    with zipfile.ZipFile(docx_path) as zf:
        return audit_word_roots(iter_word_xml(zf), allow_no_math=allow_no_math)


def print_report(report: dict[str, object]) -> None:
    files_seen = report["files_checked"]
    metrics = report["metrics"]
    print("OMML audit:")
    print(f"- files_checked: {', '.join(files_seen) if files_seen else '(none)'}")
    for key in REPORT_COUNT_KEYS:
        print(f"- {key}: {metrics[key]}")
    print(f"- image_count: {metrics['image_count']}")


def main() -> int:
    if len(sys.argv) not in (2, 3):
        print("Usage: audit_docx_omml.py <file.docx> [--allow-no-math]")
        return 2

    docx_path = Path(sys.argv[1])
    allow_no_math = len(sys.argv) == 3 and sys.argv[2] == "--allow-no-math"
    if len(sys.argv) == 3 and not allow_no_math:
        print("FAIL: unknown option; expected --allow-no-math")
        return 2
    if not docx_path.exists():
        print(f"FAIL: file not found: {docx_path}")
        return 2

    report = audit_docx(docx_path, allow_no_math=allow_no_math)
    print_report(report)

    if report["failures"]:
        print("FAIL: OMML audit failed")
        for failure in report["failures"]:
            print(f"- {failure}")
        return 1

    for note in report["notes"]:
        print(f"NOTE: {note}")

    print("PASS: OMML audit passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
