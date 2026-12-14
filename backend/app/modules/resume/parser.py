from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import fitz  # PyMuPDF
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.llm import get_llm_adapter
from app.modules.matching.jd_parser import compile_skill_term_pattern
from app.modules.matching.models import Skill
from app.modules.matching.scorer import classify_skill_mentions_in_text
from app.modules.resume.schemas import (
    ResumeEducationInput,
    ResumeEvidenceRef,
    ResumeExperienceInput,
    ResumeSkillInput,
    StructuredResumeContent,
)

SECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "summary",
        re.compile(
            r"^(summary|professional\s+summary|career\s+summary|profile|about(\s+me)?|"
            r"objective|ringkasan(\s+profil)?|profil(\s+singkat)?|tentang(\s+saya)?|deskripsi\s+diri)\b",
            re.I,
        ),
    ),
    (
        "experience",
        re.compile(
            r"^(experience|work\s+experience|professional\s+experience|employment|"
            r"pengalaman(\s+kerja|\s+organisasi|\s+magang|\s+proyek)?|riwayat\s+pekerjaan|"
            r"organizational\s+experience|internship)\b",
            re.I,
        ),
    ),
    (
        "education",
        re.compile(r"^(education|academic|pendidikan|riwayat\s+pendidikan)\b", re.I),
    ),
    (
        "skills",
        re.compile(
            r"^(skills|technical\s+skills|soft\s+skills|core\s+competencies|tools|"
            r"keahlian|kemampuan|keterampilan|skill(\s+teknis)?)\b",
            re.I,
        ),
    ),
    ("projects", re.compile(r"^(projects|selected\s+projects|proyek|portofolio)\b", re.I)),
    ("certifications", re.compile(r"^(certifications|licenses|sertifikasi|pelatihan)\b", re.I)),
    ("languages", re.compile(r"^(languages|bahasa)\b", re.I)),
]

SPACELESS_SECTION_MAP: dict[str, str] = {
    "summary": "summary",
    "professionalsummary": "summary",
    "careersummary": "summary",
    "profile": "summary",
    "aboutme": "summary",
    "about": "summary",
    "objective": "summary",
    "profil": "summary",
    "profilsingkat": "summary",
    "ringkasan": "summary",
    "ringkasanprofil": "summary",
    "tentangsaya": "summary",
    "tentang": "summary",
    "deskripsidiri": "summary",
    "experience": "experience",
    "workexperience": "experience",
    "professionalexperience": "experience",
    "employment": "experience",
    "pengalaman": "experience",
    "pengalamankerja": "experience",
    "pengalamanorganisasi": "experience",
    "pengalamanmagang": "experience",
    "riwayatpekerjaan": "experience",
    "organizationalexperience": "experience",
    "education": "education",
    "academic": "education",
    "pendidikan": "education",
    "riwayatpendidikan": "education",
    "skills": "skills",
    "technicalskills": "skills",
    "softskills": "skills",
    "corecompetencies": "skills",
    "skillteknis": "skills",
    "keahlian": "skills",
    "kemampuan": "skills",
    "keterampilan": "skills",
    "tools": "skills",
    "projects": "projects",
    "proyek": "projects",
    "certifications": "certifications",
    "sertifikasi": "certifications",
    "languages": "languages",
    "bahasa": "languages",
}

DATE_RANGE_RE = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Mei|Jun|Jul|Aug|Agu|Sep|Oct|Okt|Nov|Dec|Des)?\s*\d{4})\s*[-–—to]+\s*"
    r"((?:Jan|Feb|Mar|Apr|May|Mei|Jun|Jul|Aug|Agu|Sep|Oct|Okt|Nov|Dec|Des)?\s*\d{4}|Present|Sekarang|Current)",
    re.I,
)

CONTACT_LINE_RE = re.compile(r"(@|linkedin\.com|github\.com|https?://|\+?\d[\d\s\-()]{7,})", re.I)


@dataclass
class PageText:
    page: int
    text: str


@dataclass
class ParsedResumeResult:
    plain_text: str
    page_count: int
    structured_content: StructuredResumeContent


@dataclass
class _LineSegment:
    x0: float
    y0: float
    x1: float
    text: str


_DATE_ONLY_SEGMENT_RE = re.compile(
    r"^(?:(?:jan|feb|mar|apr|mei|may|jun|jul|agu|aug|sep|okt|oct|nov|des|dec)[a-z]*\s+)?"
    r"(?:\d{4}|(?:jan|feb|mar|apr|mei|may|jun|jul|agu|aug|sep|okt|oct|nov|des|dec)[a-z]*\s+\d{4})"
    r"(?:\s*[-–/]\s*(?:(?:jan|feb|mar|apr|mei|may|jun|jul|agu|aug|sep|okt|oct|nov|des|dec)[a-z]*\s+)?"
    r"(?:\d{4}|present|sekarang|current))?$",
    re.I,
)


def _group_segments_into_rows(segs: list[_LineSegment]) -> list[list[_LineSegment]]:
    rows: list[list[_LineSegment]] = []
    for seg in sorted(segs, key=lambda s: (s.y0, s.x0)):
        if not rows or abs(seg.y0 - rows[-1][0].y0) > 4.5:
            rows.append([seg])
        else:
            rows[-1].append(seg)
    return rows


def _extract_column_aware_page_text(page: fitz.Page) -> str:
    """Extract text in natural reading order, handling 2-column layouts cleanly."""
    words = page.get_text("words")
    if not words:
        return (page.get_text("text") or "").strip()

    page_w = float(page.rect.width or 595.0)
    # Group words into visual rows (tolerance 4 pt vertically)
    sorted_words = sorted(words, key=lambda w: (round(float(w[1]) / 4.0), float(w[0])))
    rows: list[list[tuple]] = []
    for w in sorted_words:
        if not rows or abs(float(w[1]) - float(rows[-1][0][1])) > 4.5:
            rows.append([w])
        else:
            rows[-1].append(w)

    # Split each row into horizontal segments wherever gap >= 26 pt (column gutter)
    segments: list[_LineSegment] = []
    for row in rows:
        row.sort(key=lambda w: float(w[0]))
        cur_words = [row[0]]
        for w in row[1:]:
            prev = cur_words[-1]
            gap = float(w[0]) - float(prev[2])
            if gap >= 16.0:
                segments.append(
                    _LineSegment(
                        x0=float(cur_words[0][0]),
                        y0=float(cur_words[0][1]),
                        x1=float(cur_words[-1][2]),
                        text=" ".join(str(x[4]) for x in cur_words).strip(),
                    )
                )
                cur_words = [w]
            else:
                cur_words.append(w)
        segments.append(
            _LineSegment(
                x0=float(cur_words[0][0]),
                y0=float(cur_words[0][1]),
                x1=float(cur_words[-1][2]),
                text=" ".join(str(x[4]) for x in cur_words).strip(),
            )
        )

    # Find best vertical gutter split_x in [0.35*W, 0.50*W] if 2-column layout exists
    best_split = page_w * 0.42
    best_score = -1
    for candidate_frac in (0.35, 0.38, 0.40, 0.42, 0.45, 0.48, 0.50):
        sx = page_w * candidate_frac
        left_sub = [
            s for s in segments
            if s.x1 <= sx + 6 and not _DATE_ONLY_SEGMENT_RE.match(s.text.strip())
        ]
        right_sub = [
            s for s in segments
            if s.x0 >= sx - 6 and not _DATE_ONLY_SEGMENT_RE.match(s.text.strip())
        ]
        if len(left_sub) < 3 or len(right_sub) < 3:
            continue

        # Evaluate overlapping y-band where left and right columns actually coexist
        overlap_y_min = max(min(s.y0 for s in left_sub), min(s.y0 for s in right_sub)) - 8.0
        overlap_y_max = min(max(s.y0 for s in left_sub), max(s.y0 for s in right_sub)) + 8.0
        if overlap_y_max - overlap_y_min < 28.0:
            continue

        left_in_band = [s for s in left_sub if overlap_y_min <= s.y0 <= overlap_y_max]
        right_in_band = [s for s in right_sub if overlap_y_min <= s.y0 <= overlap_y_max]
        crossing_in_band = sum(
            1
            for s in segments
            if overlap_y_min <= s.y0 <= overlap_y_max and s.x0 < sx - 10 and s.x1 > sx + 10
        )
        if len(left_in_band) < 3 or len(right_in_band) < 3:
            continue

        band_rows = _group_segments_into_rows(
            [s for s in segments if overlap_y_min <= s.y0 <= overlap_y_max]
        )
        # Reject multi-column skill/chip grids (>= 3 horizontally aligned items per row)
        grid_rows = sum(1 for row in band_rows if len(row) >= 3)
        if band_rows and grid_rows >= len(band_rows) * 0.5:
            continue

        has_prose = any(len(s.text.split()) >= 3 for s in (left_in_band + right_in_band))
        if not has_prose and (len(left_in_band) < 4 or len(right_in_band) < 4):
            continue

        score = min(len(left_in_band), len(right_in_band)) - crossing_in_band * 2
        if score >= 3 and score > best_score:
            best_score = score
            best_split = sx

    is_two_column = best_score >= 3
    if not is_two_column:
        # Single-column: re-merge segments on same y-row and output top-to-bottom
        merged_lines: list[str] = []
        row_buf: list[_LineSegment] = []
        for seg in sorted(segments, key=lambda s: (s.y0, s.x0)):
            if not row_buf or abs(seg.y0 - row_buf[0].y0) > 4.5:
                if row_buf:
                    merged_lines.append(" ".join(s.text for s in row_buf))
                row_buf = [seg]
            else:
                row_buf.append(seg)
        if row_buf:
            merged_lines.append(" ".join(s.text for s in row_buf))
        return "\n".join(merged_lines).strip()

    # Band-based ordering for 2-column layouts:
    # Full-width segments (spanning across best_split) divide the page into bands;
    # within each non-full-width band, emit left column top-to-bottom then right column top-to-bottom.
    ordered_lines: list[str] = []
    left_band: list[_LineSegment] = []
    right_band: list[_LineSegment] = []

    def flush_band() -> None:
        if left_band:
            left_band.sort(key=lambda s: (s.y0, s.x0))
            ordered_lines.extend(s.text for s in left_band)
            left_band.clear()
        if right_band:
            right_band.sort(key=lambda s: (s.y0, s.x0))
            ordered_lines.extend(s.text for s in right_band)
            right_band.clear()

    for seg in sorted(segments, key=lambda s: (s.y0, s.x0)):
        spans_gutter = seg.x0 < best_split - 12 and seg.x1 > best_split + 12
        if spans_gutter:
            flush_band()
            ordered_lines.append(seg.text)
        elif seg.x1 <= best_split + 12:
            left_band.append(seg)
        else:
            right_band.append(seg)
    flush_band()

    return "\n".join(ordered_lines).strip()


def extract_pdf_pages(pdf_bytes: bytes) -> list[PageText]:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        pages: list[PageText] = []
        for idx in range(doc.page_count):
            page_text = _extract_column_aware_page_text(doc[idx])
            pages.append(PageText(page=idx + 1, text=page_text))
        return pages
    finally:
        doc.close()


def _detect_section_header(line: str) -> str | None:
    cleaned = line.strip().strip(":").strip("-").strip()
    if not cleaned or len(cleaned) > 56:
        return None
    for section_name, pattern in SECTION_PATTERNS:
        if pattern.match(cleaned):
            return section_name

    # Handle letter-spaced headers like "P R O F I L", "P E N G A L A M A N K E R JA"
    spaceless = re.sub(r"[^a-zA-Z]", "", cleaned).lower()
    if spaceless in SPACELESS_SECTION_MAP:
        return SPACELESS_SECTION_MAP[spaceless]
    return None


def _split_sections(pages: list[PageText]) -> dict[str, list[tuple[int, str]]]:
    sections: dict[str, list[tuple[int, str]]] = {"header": []}
    current_section = "header"

    for page_item in pages:
        for raw_line in page_item.text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            detected = _detect_section_header(line)
            if detected:
                current_section = detected
                sections.setdefault(current_section, [])
                continue
            sections.setdefault(current_section, []).append((page_item.page, line))
    return sections


def _extract_skills_from_text(
    plain_text: str,
    sections: dict[str, list[tuple[int, str]]],
    db: Session,
) -> list[ResumeSkillInput]:
    taxonomy_skills = db.query(Skill).filter(Skill.is_active.is_(True)).all()
    lower_text = plain_text.lower()
    found: dict[str, ResumeSkillInput] = {}

    for skill in taxonomy_skills:
        terms = [skill.canonical_name] + list(skill.aliases or [])
        for term in terms:
            t_clean = term.strip()
            if not t_clean:
                continue
            pattern = compile_skill_term_pattern(t_clean)
            match = pattern.search(lower_text)
            if match:
                in_skills_sec = any(pattern.search(line) for _, line in sections.get("skills", []))
                in_exp_sec = any(pattern.search(line) for _, line in sections.get("experience", []))
                if not in_skills_sec:
                    mentions = classify_skill_mentions_in_text(plain_text, [t_clean])
                    if not mentions["positive"] and (mentions["negative"] or mentions["aspirational"]):
                        continue
                start = max(0, match.start() - 35)
                end = min(len(plain_text), match.end() + 35)
                snippet = plain_text[start:end].replace("\n", " ").strip()
                section_name = (
                    "skills"
                    if in_skills_sec
                    else ("experience" if in_exp_sec else "document")
                )
                found[skill.canonical_name] = ResumeSkillInput(
                    name=skill.canonical_name,
                    canonical_name=skill.canonical_name,
                    evidence_text=snippet,
                    evidence_section=section_name,
                    confidence=0.95 if section_name in {"skills", "experience"} else 0.85,
                )
                break

    for _, line in sections.get("skills", []):
        cleaned_line = re.sub(r"^[•\-*]\s*", "", line)
        if cleaned_line.lower() in {"programming", "tools", "frameworks", "databases"}:
            continue
        for token in re.split(r"[,;|/•]", cleaned_line):
            item = token.strip()
            if 2 <= len(item) <= 40 and item.lower() not in {k.lower() for k in found}:
                if len(item.split()) <= 4:
                    found[item] = ResumeSkillInput(
                        name=item,
                        canonical_name=None,
                        evidence_text=line[:160],
                        evidence_section="skills",
                        confidence=0.75,
                    )

    return list(found.values())


def _parse_experiences(
    lines: list[tuple[int, str]],
) -> tuple[list[ResumeExperienceInput], bool]:
    if not lines:
        return [], True

    entries: list[ResumeExperienceInput] = []
    current_lines: list[tuple[int, str]] = []
    low_confidence = False

    def flush_entry(buf: list[tuple[int, str]]) -> None:
        nonlocal low_confidence
        if not buf:
            return
        first_page, header_line = buf[0]
        dates = DATE_RANGE_RE.search(" ".join(line for _, line in buf[:3]))
        start_date = dates.group(1).strip() if dates else None
        end_date = dates.group(2).strip() if dates else None
        is_current = bool(end_date and end_date.lower() in {"present", "sekarang", "current"})

        role_title = header_line
        company = ""
        if " - " in header_line:
            parts = header_line.split(" - ", 1)
            role_title, company = parts[0].strip(), parts[1].strip()
        elif " – " in header_line:
            parts = header_line.split(" – ", 1)
            role_title, company = parts[0].strip(), parts[1].strip()
        elif " at " in header_line.lower():
            parts = re.split(r"\s+at\s+", header_line, maxsplit=1, flags=re.I)
            role_title, company = parts[0].strip(), parts[1].strip()
        elif len(buf) > 1 and not buf[1][1].startswith(("•", "-", "*")):
            company = buf[1][1].strip()

        bullets = [
            re.sub(r"^[•\-*]\s*", "", line).strip()
            for _, line in buf[1:]
            if line.startswith(("•", "-", "*"))
        ]
        body_text = "\n".join(line for _, line in buf[1:])
        conf = 0.9 if (company and dates) else 0.65
        if conf < 0.75:
            low_confidence = True

        entries.append(
            ResumeExperienceInput(
                role_title=role_title[:255],
                company=company[:255],
                start_date=start_date,
                end_date=end_date,
                is_current=is_current,
                description=body_text[:2000],
                achievements=bullets[:10],
                evidence=ResumeEvidenceRef(
                    page=first_page,
                    section="experience",
                    snippet=header_line[:200],
                ),
                confidence=conf,
            )
        )

    for page, line in lines:
        # Group entries when a new date range appears (or header after description body)
        is_bullet = line.startswith(("•", "-", "*"))
        has_date = bool(DATE_RANGE_RE.search(line))
        prev_has_date = any(DATE_RANGE_RE.search(line_text) for _, line_text in current_lines)
        if current_lines and not is_bullet and has_date and prev_has_date and ":" not in line:
            flush_entry(current_lines)
            current_lines = [(page, line)]
        else:
            current_lines.append((page, line))
    flush_entry(current_lines)
    return entries, low_confidence


def _parse_educations(lines: list[tuple[int, str]]) -> list[ResumeEducationInput]:
    if not lines:
        return []
    entries: list[ResumeEducationInput] = []
    chunk: list[str] = []

    def flush_chunk(buf: list[str]) -> None:
        if not buf:
            return
        dates = DATE_RANGE_RE.search(" ".join(buf))
        entries.append(
            ResumeEducationInput(
                institution=buf[0][:255],
                degree=buf[1][:255] if len(buf) > 1 else None,
                start_date=dates.group(1).strip() if dates else None,
                end_date=dates.group(2).strip() if dates else None,
                description="\n".join(buf)[:1000],
                confidence=0.85 if dates else 0.7,
            )
        )

    inst_re = re.compile(r"\b(universitas|institut|politeknik|sekolah|smk|sma|university|college)\b", re.I)
    for _, line in lines:
        if chunk and inst_re.search(line):
            flush_chunk(chunk)
            chunk = [line]
        else:
            chunk.append(line)
    flush_chunk(chunk)
    return entries


def parse_resume_pdf(
    pdf_bytes: bytes,
    db: Session,
    settings: Settings,
) -> ParsedResumeResult | None:
    pages = extract_pdf_pages(pdf_bytes)
    plain_text = "\n\n".join(p.text for p in pages if p.text).strip()
    non_ws_count = len(re.sub(r"\s+", "", plain_text))

    if non_ws_count < 30:
        return None

    sections = _split_sections(pages)
    header_lines = [
        line for _, line in sections.get("header", []) if not CONTACT_LINE_RE.search(line)
    ]
    headline = (
        header_lines[1]
        if len(header_lines) > 1 and len(header_lines[1]) <= 90
        else (header_lines[0] if header_lines else None)
    )
    summary_lines = [line for _, line in sections.get("summary", [])]
    if not summary_lines and len(header_lines) > 1:
        # Fallback: capture intro paragraph in header if no explicit summary section exists
        intro = [line_text for line_text in header_lines[1:] if len(line_text) > 40]
        summary_lines = intro
    summary = " ".join(summary_lines).strip() if summary_lines else None

    experiences, exp_low_conf = _parse_experiences(sections.get("experience", []))
    educations = _parse_educations(sections.get("education", []))
    skills = _extract_skills_from_text(plain_text, sections, db)

    low_conf_fields: list[str] = []
    warnings: list[str] = []
    if not summary:
        low_conf_fields.append("summary")
    if not experiences or exp_low_conf:
        low_conf_fields.append("experiences")
    if not skills:
        low_conf_fields.append("skills")
        warnings.append("Tidak banyak skill eksplisit terdeteksi; mohon periksa dan lengkapi daftar skill.")

    llm = get_llm_adapter(settings)
    llm_res = llm.complete_json_with_meta(
        system_instruction=(
            "Normalize resume headline if clearly stated. Never invent experience or skills."
        ),
        untrusted_payload={
            "task": "disambiguate_resume",
            "headline": headline,
            "summary": summary,
        },
        schema_hint='{"normalized_headline": "string | null", "notes": ["string"]}',
    )
    llm_result: dict[str, Any] = llm_res.data if llm_res.status != "failed" else {}
    if isinstance(llm_result.get("normalized_headline"), str) and llm_result["normalized_headline"].strip():
        cleaned_hl = re.sub(r"<[^>]+>", "", llm_result["normalized_headline"]).strip()
        if cleaned_hl:
            headline = cleaned_hl[:255]

    structured = StructuredResumeContent(
        headline=headline[:255] if headline else None,
        summary=summary[:4000] if summary else None,
        experiences=experiences,
        educations=educations,
        skills=skills,
        languages=[line for _, line in sections.get("languages", [])][:10],
        certifications=[line for _, line in sections.get("certifications", [])][:10],
        low_confidence_fields=low_conf_fields,
        extraction_warnings=warnings,
    )
    return ParsedResumeResult(
        plain_text=plain_text,
        page_count=len(pages),
        structured_content=structured,
    )
