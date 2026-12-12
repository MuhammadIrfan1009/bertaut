from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

import fitz  # PyMuPDF for page count verification
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from app.modules.cv.schemas import CVStructuredContent


def detect_layout_warnings(
    content: CVStructuredContent,
    max_recommended_pages: int = 2,
    actual_page_count: int | None = None,
) -> list[str]:
    warnings: list[str] = []
    if actual_page_count is not None and actual_page_count > max_recommended_pages:
        warnings.append(
            f"Tata letak melebihi batas rekomendasi {max_recommended_pages} halaman "
            f"(saat ini {actual_page_count} halaman). Pertimbangkan meringkas deskripsi."
        )
    if len(content.summary) > 900:
        warnings.append("Ringkasan melebihi 900 karakter dan berisiko mendorong konten ke halaman berikutnya.")
    if len(content.experience) > 8:
        warnings.append("Jumlah entri pengalaman cukup padat (> 8); pertimbangkan memfokuskan peran paling relevan.")
    return warnings


def build_cv_pdf_bytes(
    content: CVStructuredContent,
    layout_config: dict | None = None,
) -> tuple[bytes, list[str]]:
    cfg = layout_config or {}
    accent_hex = str(cfg.get("accent_color") or "#186B53")
    max_pages = int(cfg.get("max_recommended_pages") or 2)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=content.contact.full_name or "Curriculum Vitae",
        author="bertaut CV Studio",
    )

    styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "CVName",
        parent=styles["Heading1"],
        fontSize=17,
        textColor=colors.HexColor(accent_hex),
        spaceAfter=2,
    )
    headline_style = ParagraphStyle(
        "CVHeadline",
        parent=styles["Normal"],
        fontSize=10.5,
        textColor=colors.HexColor("#374151"),
        spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "CVMeta",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "CVSection",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor(accent_hex),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "CVBody",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#111827"),
        spaceAfter=3,
    )

    story: list = []
    full_name = escape(content.contact.full_name or "Nama Kandidat")
    story.append(Paragraph(full_name, name_style))
    if content.headline:
        story.append(Paragraph(escape(content.headline), headline_style))

    contact_parts = [
        p
        for p in [
            content.contact.email,
            content.contact.phone,
            content.contact.location,
        ]
        if p
    ]
    if contact_parts:
        story.append(Paragraph(escape(" | ".join(contact_parts)), meta_style))

    story.append(HRFlowable(width="100%", thickness=0.8, color=colors.HexColor(accent_hex)))

    def render_section(sec: str) -> None:
        if sec == "summary" and content.summary.strip():
            story.append(Paragraph("Ringkasan Profil", section_style))
            story.append(Paragraph(escape(content.summary.strip()), body_style))
        elif sec == "skills" and content.skills:
            story.append(Paragraph("Keahlian", section_style))
            story.append(Paragraph(escape(", ".join(content.skills)), body_style))
        elif sec == "experience" and content.experience:
            story.append(Paragraph("Pengalaman Kerja", section_style))
            for exp in content.experience:
                dates = " - ".join(
                    p for p in [exp.start_date, "Sekarang" if exp.is_current else exp.end_date] if p
                )
                title_line = f"<b>{escape(exp.role_title)}</b>"
                if exp.company:
                    title_line += f" — {escape(exp.company)}"
                if dates:
                    title_line += f" <i>({escape(dates)})</i>"
                story.append(Paragraph(title_line, body_style))
                if exp.description.strip():
                    story.append(Paragraph(escape(exp.description.strip()), body_style))
                for ach in exp.achievements:
                    if ach.strip():
                        story.append(Paragraph(f"• {escape(ach.strip())}", body_style))
                story.append(Spacer(1, 3))
        elif sec == "education" and content.education:
            story.append(Paragraph("Pendidikan", section_style))
            for edu in content.education:
                line = f"<b>{escape(edu.institution)}</b>"
                sub = " ".join(p for p in [edu.degree, edu.field] if p)
                if sub:
                    line += f" — {escape(sub)}"
                dates = " - ".join(p for p in [edu.start_date, edu.end_date] if p)
                if dates:
                    line += f" <i>({escape(dates)})</i>"
                story.append(Paragraph(line, body_style))
        elif sec == "projects" and content.projects:
            story.append(Paragraph("Proyek", section_style))
            for proj in content.projects:
                line = f"<b>{escape(proj.name)}</b>"
                if proj.url:
                    line += f" ({escape(proj.url)})"
                story.append(Paragraph(line, body_style))
                if proj.description.strip():
                    story.append(Paragraph(escape(proj.description.strip()), body_style))
        elif sec == "certifications" and content.certifications:
            story.append(Paragraph("Sertifikasi", section_style))
            for c in content.certifications:
                story.append(Paragraph(f"• {escape(c)}", body_style))
        elif sec == "languages" and content.languages:
            story.append(Paragraph("Bahasa", section_style))
            story.append(Paragraph(escape(", ".join(content.languages)), body_style))
        elif sec == "awards" and content.awards:
            story.append(Paragraph("Penghargaan", section_style))
            for a in content.awards:
                story.append(Paragraph(f"• {escape(a)}", body_style))
        elif sec == "links" and content.links:
            story.append(Paragraph("Tautan", section_style))
            for lk in content.links:
                story.append(Paragraph(f"• {escape(lk.label)}: {escape(lk.url)}", body_style))

    for section_key in content.section_order:
        render_section(section_key)

    doc.build(story)
    pdf_bytes = buffer.getvalue()

    rendered_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        page_count = rendered_doc.page_count
    finally:
        rendered_doc.close()

    warnings = detect_layout_warnings(
        content, max_recommended_pages=max_pages, actual_page_count=page_count
    )
    return pdf_bytes, warnings
