"""Local DOCX and PDF exports for saved tailored resume versions."""
from __future__ import annotations

import io
import re
from html import escape
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, HRFlowable, KeepTogether

try:
    _FONT_DIR = Path(__import__("reportlab").__file__).resolve().parent / "fonts"
    pdfmetrics.registerFont(TTFont("AutoApplyVera", str(_FONT_DIR / "Vera.ttf")))
    pdfmetrics.registerFont(TTFont("AutoApplyVera-Bold", str(_FONT_DIR / "VeraBd.ttf")))
    PDF_FONT = "AutoApplyVera"
    PDF_FONT_BOLD = "AutoApplyVera-Bold"
except Exception:
    PDF_FONT = "Helvetica"
    PDF_FONT_BOLD = "Helvetica-Bold"


def _header_lines(header: dict[str, Any]) -> tuple[str, str]:
    name = str(header.get("full_name") or "Your Name").strip()
    contacts = [
        str(header.get(key) or "").strip()
        for key in ("email", "phone", "location")
        if str(header.get(key) or "").strip()
    ]
    links = [
        str(header.get(key) or "").strip()
        for key in ("linkedin_url", "github_url", "portfolio_url")
        if str(header.get(key) or "").strip()
    ]
    return name, " | ".join(contacts + links)


def _included_sections(version: Any) -> list[dict]:
    return [
        section for section in (version.sections or [])
        if isinstance(section, dict) and section.get("included", True)
    ]


def _safe_filename(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", value or "tailored-resume").strip("-").lower()
    return slug[:90] or "tailored-resume"


def build_resume_docx(version: Any) -> bytes:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.52)
    section.bottom_margin = Inches(0.52)
    section.left_margin = Inches(0.62)
    section.right_margin = Inches(0.62)

    normal = document.styles["Normal"]
    normal.font.name = "Aptos"
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = RGBColor(38, 49, 67)
    normal.paragraph_format.space_after = Pt(2.5)

    name, contact = _header_lines(version.header or {})
    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(name)
    run.bold = True
    run.font.name = "Aptos Display"
    run.font.size = Pt(19)
    run.font.color.rgb = RGBColor(27, 43, 68)

    if contact:
        p = document.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(5)
        r = p.add_run(contact)
        r.font.size = Pt(8)
        r.font.color.rgb = RGBColor(94, 108, 130)

    if (version.summary or "").strip():
        p = document.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run("PROFESSIONAL SUMMARY")
        run.bold = True
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(91, 83, 196)
        p = document.add_paragraph(version.summary.strip())
        p.paragraph_format.space_after = Pt(5)

    for item in _included_sections(version):
        heading = str(item.get("heading") or "Section").strip()
        p = document.add_paragraph()
        p.paragraph_format.space_before = Pt(5)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(heading.upper())
        run.bold = True
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(91, 83, 196)

        for raw in item.get("paragraphs") or []:
            text = str(raw).strip()
            if not text:
                continue
            is_bullet = bool(re.match(r"^[•▪◦*-]\s+", text))
            display = re.sub(r"^[•▪◦*-]\s+", "", text) if is_bullet else text
            p = document.add_paragraph(style="List Bullet" if is_bullet else "Normal")
            p.paragraph_format.left_indent = Inches(0.18) if is_bullet else Inches(0)
            p.paragraph_format.space_after = Pt(1.5)
            p.paragraph_format.keep_together = True
            p.add_run(display)

    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def build_resume_pdf(version: Any) -> bytes:
    output = io.BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=13 * mm,
        bottomMargin=15 * mm,
        title=f"{version.header.get('full_name', 'Resume')} — {version.role_title}",
        author=str(version.header.get("full_name", "")),
    )
    base = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "ResumeName", parent=base["Title"], fontName=PDF_FONT_BOLD,
        fontSize=18, leading=21, alignment=TA_CENTER,
        textColor=colors.HexColor("#1b2b44"), spaceAfter=3,
    )
    contact_style = ParagraphStyle(
        "ResumeContact", parent=base["Normal"], fontName=PDF_FONT,
        fontSize=7.5, leading=10, alignment=TA_CENTER,
        textColor=colors.HexColor("#5e6c82"), spaceAfter=6,
    )
    section_style = ParagraphStyle(
        "ResumeSection", parent=base["Heading2"], fontName=PDF_FONT_BOLD,
        fontSize=9.5, leading=12, textColor=colors.HexColor("#5b53c4"),
        spaceBefore=7, spaceAfter=3, keepWithNext=True,
    )
    body_style = ParagraphStyle(
        "ResumeBody", parent=base["BodyText"], fontName=PDF_FONT,
        fontSize=8.5, leading=11, textColor=colors.HexColor("#263143"),
        spaceAfter=2.5, alignment=TA_LEFT,
    )
    bullet_style = ParagraphStyle(
        "ResumeBullet", parent=body_style, leftIndent=10, firstLineIndent=-7,
        bulletIndent=0, spaceAfter=2,
    )

    name, contact = _header_lines(version.header or {})
    story = [Paragraph(escape(name), name_style)]
    if contact:
        story.append(Paragraph(escape(contact).replace(" | ", " &nbsp; | &nbsp; "), contact_style))
    story.append(HRFlowable(width="100%", thickness=0.7, color=colors.HexColor("#d9deea"), spaceAfter=4))

    if (version.summary or "").strip():
        story.append(Paragraph("PROFESSIONAL SUMMARY", section_style))
        story.append(Paragraph(escape(version.summary.strip()).replace("\n", "<br/>"), body_style))

    for item in _included_sections(version):
        heading = escape(str(item.get("heading") or "Section").strip().upper())
        story.append(Paragraph(heading, section_style))
        for raw in item.get("paragraphs") or []:
            text = str(raw).strip()
            if not text:
                continue
            is_bullet = bool(re.match(r"^[•▪◦*-]\s+", text))
            display = re.sub(r"^[•▪◦*-]\s+", "", text) if is_bullet else text
            paragraph = Paragraph(escape(display).replace("\n", "<br/>"), bullet_style if is_bullet else body_style, bulletText="•" if is_bullet else None)
            story.append(paragraph)

    def draw_footer(canvas, document):
        canvas.saveState()
        canvas.setFont(PDF_FONT, 7)
        canvas.setFillColor(colors.HexColor("#8a94a6"))
        canvas.drawString(16 * mm, 8 * mm, f"Prepared for {version.role_title} · {version.company}")
        canvas.drawRightString(A4[0] - 16 * mm, 8 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return output.getvalue()


def resume_export_filename(version: Any, extension: str) -> str:
    return f"{_safe_filename(version.role_title)}-{_safe_filename(version.company)}-v{version.version_number}.{extension}"
