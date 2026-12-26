"""Bootstrap access to the thai-math-docx engine's general (math-free) surface.

This is thai-docx's single seam entrypoint: import it to reach the engine's Thai
run/table/heading builder and the unified QA gate, WITHOUT hardcoding paths and
WITHOUT importing any math authoring/scanner module. See SKILL.md § Orchestration.

The engine is located relative to this file's install path (…/thai-docx/scripts →
…/thai-math-docx/scripts), so it works wherever the skill bundle is installed.
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

_ENGINE = Path(__file__).resolve().parents[2] / "thai-math-docx" / "scripts"
if not _ENGINE.exists():  # pragma: no cover - preflight is the friendly check
    raise RuntimeError(
        f"thai-math-docx engine not found at {_ENGINE}; run thai-docx/scripts/preflight.py"
    )
if str(_ENGINE) not in sys.path:
    sys.path.insert(0, str(_ENGINE))

# General (math-free) engine surface only. Never import the math modules
# (thai_math_expr, audit_docx_omml, audit_docx_math_in_text, thai_math_source_adapter):
# importing this module must not pull math authoring code onto the general path.
import thai_math_docx_builder as builder  # noqa: E402
import thai_math_docx_qa as qa  # noqa: E402

# thai-docx builds every document in the "prose" font profile (DEC-010): uniform
# TH Sarabun New 16 for Latin AND Complex script. Always wrap document creation
# and paragraph/table building in this context so both the docDefaults and every
# run get the prose fonts:
#
#     with engine.font_profile("prose"):
#         doc = engine.builder.new_document()
#         engine.builder.add_paragraph(doc, [...])
#         engine.builder.save_docx(doc, path)
#
font_profile = builder.font_profile


def new_prose_document():
    """A new document already in the prose profile's docDefaults. Build its body
    inside `with engine.font_profile("prose"):` so the runs match."""
    return builder.new_document(profile="prose")


def math_free_contract(*, layout: str = "standard-a4", media: str = "none",
                       source_mode: str = "generated") -> dict[str, Any]:
    """A QA contract for a Thai document WITHOUT math (math.required = False).

    Under this contract the engine's plain-text-math scan is correctly skipped
    (thai-docx seam / CHG-001), so ordinary prose relations like "คะแนน ≥ 80"
    do not false-fail.
    """
    return qa.normalize_contract({
        "schema_version": "1.0.0",
        "layout": layout,
        "media": media,
        "source_mode": source_mode,
        "math": {"required": False},
    })


_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_SIG_NAME_RE = re.compile(r"^\([ก-๙.\s]{3,80}\)$")
_SIG_ROLE_RE = re.compile(r"^(ตำแหน่ง|รองผู้อำนวยการ|ผู้อำนวยการ|หัวหน้า|เลขานุการ)")
_SIG_DOT_RE = re.compile(r"^(ลงชื่อ\s*\.{3,}|\.{5,})$")


def _audit_signature_tab_alignment(path: str | Path) -> list[str]:
    """Warn when signature/name/position lines rely on leading tabs or runs of spaces
    instead of paragraph indent + center alignment (which drifts after edits)."""
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(path) as z:
            if "word/document.xml" not in z.namelist():
                return warnings
            root = ET.fromstring(z.read("word/document.xml"))
    except (OSError, zipfile.BadZipFile, ET.ParseError):
        return warnings

    p_tag = f"{{{_W_NS}}}p"
    t_tag = f"{{{_W_NS}}}t"
    tab_tag = f"{{{_W_NS}}}tab"

    for idx, p in enumerate(root.iter(p_tag), start=1):
        raw_text = "".join(t.text or "" for t in p.iter(t_tag))
        stripped = raw_text.strip()
        if not stripped or len(stripped) > 100:
            continue
        is_sig = bool(
            _SIG_NAME_RE.match(stripped)
            or _SIG_ROLE_RE.match(stripped)
            or _SIG_DOT_RE.match(stripped)
        )
        if not is_sig:
            continue
        has_tab = p.find(f".//{tab_tag}") is not None
        leading_spaces = len(raw_text) - len(raw_text.lstrip(" "))
        if has_tab or leading_spaces >= 4:
            kind = "tab(s)" if has_tab else f"{leading_spaces} leading spaces"
            warnings.append(
                f"word/document.xml paragraph #{idx} uses {kind} to position signature line "
                f"{stripped[:50]!r}; replace with shared indent + center alignment (or borderless 2-column table)"
            )
    return warnings


def audit_prose(path, **contract_kwargs) -> dict[str, Any]:
    """Run the unified QA gate on a Thai (no-math) document."""
    report = qa.audit_docx(str(path), math_free_contract(**contract_kwargs), mode="check")
    if report.get("verdict") != "BLOCKED":
        sig_warnings = _audit_signature_tab_alignment(path)
        report.setdefault("checks", []).append({
            "id": "signature-tab-alignment",
            "status": "REVIEW" if sig_warnings else "PASS",
            "summary": (
                "Signature/position lines use manual tabs or spaces for alignment"
                if sig_warnings
                else "No tab/space-aligned signature block lines detected"
            ),
            "metrics": {"warning_count": len(sig_warnings)},
        })
        if sig_warnings:
            report.setdefault("review_items", []).extend(sig_warnings)
            report["needs_word_review"] = True
    return report
