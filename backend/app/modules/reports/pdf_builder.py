from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.modules.matching.models import Analysis


def build_analysis_report_pdf(analysis: Analysis) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"bertaut Report - {analysis.id}",
        author="bertaut",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BertautTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#186B53"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "BertautH2",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#1F2937"),
        spaceBefore=12,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "BertautBody",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#111827"),
    )
    muted_style = ParagraphStyle(
        "BertautMuted",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#4B5563"),
    )

    job_snap = analysis.job_snapshot or {}
    job_title = escape(str(job_snap.get("title") or "Target Role"))
    company = escape(str(job_snap.get("company") or "-"))
    date_str = analysis.created_at.strftime("%Y-%m-%d %H:%M UTC")

    story: list = [
        Paragraph("bertaut. — Laporan Analisis Kecocokan CV", title_style),
        Paragraph(
            f"Posisi Target: <b>{job_title}</b> | Perusahaan: <b>{company}</b><br/>"
            f"ID Analisis: {escape(analysis.id)} | Tanggal: {escape(date_str)} | "
            f"Versi Skor: {escape(analysis.score_version)}",
            muted_style,
        ),
        Spacer(1, 8),
    ]

    if analysis.insufficient_information:
        reason = escape(
            analysis.insufficient_reason
            or "Informasi pada CV atau deskripsi pekerjaan belum mencukupi untuk menghitung skor."
        )
        story.append(
            Paragraph(
                f"<b>Status: Informasi Belum Cukup</b><br/>{reason}",
                body_style,
            )
        )
    else:
        story.append(
            Paragraph(
                f"<b>Skor Keselarasan Bukti: {analysis.score_numeric}/100</b> "
                f"(Kepercayaan data: {int(analysis.confidence_numeric * 100)}%, "
                f"Cakupan data: {int(analysis.data_coverage * 100)}%)",
                body_style,
            )
        )

    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "<i>Caveat metodologi: Skor mencerminkan keselarasan bukti antara isi CV dan persyaratan "
            "tertulis pada deskripsi pekerjaan. Skor ini bukan prediksi peluang diterima kerja atau lolos ATS.</i>",
            muted_style,
        )
    )

    # Dimensions table
    story.append(Paragraph("Rincian Dimensi Penilaian", h2_style))
    dim_rows = [["Dimensi", "Bobot", "Skor", "Penjelasan"]]
    for d in analysis.dimensions:
        dim_rows.append(
            [
                Paragraph(escape(d.dimension.replace("_", " ").title()), body_style),
                f"{int(d.weight * 100)}%",
                f"{d.score}/100" if d.score is not None else "-",
                Paragraph(escape(d.explanation), body_style),
            ]
        )
    dim_table = Table(dim_rows, colWidths=[38 * mm, 16 * mm, 20 * mm, 98 * mm])
    dim_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#186B53")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(dim_table)

    # Findings
    story.append(Paragraph("Temuan Persyaratan (Findings)", h2_style))
    story.append(
        Paragraph(
            "Catatan: Status 'Tidak ditemukan di CV' berarti belum ada bukti tertulis di CV, "
            "bukan bukti bahwa kandidat tidak memiliki kemampuan tersebut.",
            muted_style,
        )
    )
    story.append(Spacer(1, 4))
    status_labels = {
        "matched": "Ditemukan di CV",
        "partial": "Bukti Parsial",
        "not_found_in_resume": "Tidak Ditemukan di CV",
        "unclear": "Perlu Klarifikasi",
    }
    for f in analysis.findings[:25]:
        badge = status_labels.get(f.status, f.status)
        ev = escape(f.evidence_text or "-")
        story.append(
            Paragraph(
                f"• <b>[{escape(badge)}] {escape(f.label)}</b>: {ev}",
                body_style,
            )
        )

    # Recommendations
    story.append(Paragraph("Rekomendasi Perbaikan CV", h2_style))
    recs = analysis.recommendations or []
    if not recs:
        story.append(Paragraph("Tidak ada rekomendasi tambahan.", body_style))
    else:
        for rec in recs:
            rec_type = (
                "Klaim Baru (Perlu Konfirmasi)"
                if rec.get("requires_user_confirmation")
                else "Perbaikan Kalimat"
            )
            title = escape(str(rec.get("title", "")))
            sugg = escape(str(rec.get("suggestion", "")))
            src = escape(str(rec.get("source_evidence", "")))
            story.append(
                Paragraph(
                    f"• <b>[{rec_type}] {title}</b><br/>"
                    f"{sugg}<br/>"
                    f"<i>Sumber bukti: {src}</i>",
                    body_style,
                )
            )
            story.append(Spacer(1, 4))

    doc.build(story)
    return buffer.getvalue()
