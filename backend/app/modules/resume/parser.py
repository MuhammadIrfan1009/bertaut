from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import fitz  # PyMuPDF
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.llm import get_llm_adapter
from app.modules.matching.models import Skill
from app.modules.resume.schemas import (
    ResumeEducationInput,
    ResumeEvidenceRef,
    ResumeExperienceInput,
    ResumeSkillInput,
    StructuredResumeContent,
)

SECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("summary", re.compile(r"^(summary|profile|about(\s+me)?|ringkasan|profil|tentang(\s+saya)?)\b", re.I)),
    (
        "experience",
        re.compile(
            r"^(experience|work\s+experience|employment|pengalaman(\s+kerja)?|riwayat\s+pekerjaan)\b",
            re.I,
        ),
    ),
    (
        "education",
        re.compile(r"^(education|academic|pendidikan|riwayat\s+pendidikan)\b", re.I),
    ),
    (
        "skills",
        re.compile(r"^(skills|technical\s+skills|core\s+competencies|keahlian|kemampuan|keterampilan)\b", re.I),
    ),
    ("projects", re.compile(r"^(projects|selected\s+projects|proyek)\b", re.I)),
    ("certifications", re.compile(r"^(certifications|licenses|sertifikasi)\b", re.I)),
    ("languages", re.compile(r"^(languages|bahasa)\b", re.I)),
]

DATE_RANGE_RE = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Mei|Jun|Jul|Aug|Agu|Sep|Oct|Okt|Nov|Dec|Des)?\s*\d{4})\s*[-–—to]+\s*"
    r"((?:Jan|Feb|Mar|Apr|May|Mei|Jun|Jul|Aug|Agu|Sep|Oct|Okt|Nov|Dec|Des)?\s*\d{4}|Present|Sekarang|Current)",
    re.I,
)


@dataclass
class PageText:
    page: int
    text: str


@dataclass
class ParsedResumeResult:
    plain_text: str
    page_count: int
    structured_content: StructuredResumeContent


def extract_pdf_pages(pdf_bytes: bytes) -> list[PageText]:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        pages: list[PageText] = []
        for idx in range(doc.page_count):
            page_text = doc[idx].get_text("text") or ""
            pages.append(PageText(page=idx + 1, text=page_text.strip()))
        return pages
    finally:
        doc.close()


def _detect_section_header(line: str) -> str | None:
    cleaned = line.strip().strip(":").strip("-").strip()
    if not cleaned or len(cleaned) > 48:
        return None
    for section_name, pattern in SECTION_PATTERNS:
        if pattern.match(cleaned):
            return section_name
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
            pattern = re.compile(rf"(?<!\w){re.escape(t_clean.lower())}(?!\w)", re.I)
            match = pattern.search(lower_text)
            if match:
                start = max(0, match.start() - 35)
                end = min(len(plain_text), match.end() + 35)
                snippet = plain_text[start:end].replace("\n", " ").strip()
                section_name = "skills" if any(
                    pattern.search(line) for _, line in sections.get("skills", [])
                ) else "document"
                found[skill.canonical_name] = ResumeSkillInput(
                    name=skill.canonical_name,
                    canonical_name=skill.canonical_name,
                    evidence_text=snippet,
                    evidence_section=section_name,
                    confidence=0.95 if section_name == "skills" else 0.85,
                )
                break

    # Also capture comma/bullet separated items directly from explicit skills section
    for _, line in sections.get("skills", []):
        cleaned_line = re.sub(r"^[•\-*]\s*", "", line)
        for token in re.split(r"[,;|/•]", cleaned_line):
            item = token.strip()
            if 2 <= len(item) <= 40 and item.lower() not in {k.lower() for k in found}:
                # Avoid capturing full prose sentences as skills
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
        is_bullet = line.startswith(("•", "-", "*"))
        has_date = bool(DATE_RANGE_RE.search(line))
        if current_lines and not is_bullet and (has_date or (" - " in line) or (" at " in line.lower())):
            flush_entry(current_lines)
            current_lines = [(page, line)]
        else:
            current_lines.append((page, line))
    flush_entry(current_lines)
    return entries, low_confidence


def _parse_educations(lines: list[tuple[int, str]]) -> list[ResumeEducationInput]:
    if not lines:
        return []
    first_line = lines[0][1]
    dates = DATE_RANGE_RE.search(" ".join(line for _, line in lines[:3]))
    return [
        ResumeEducationInput(
            institution=first_line[:255],
            degree=lines[1][1][:255] if len(lines) > 1 else None,
            start_date=dates.group(1).strip() if dates else None,
            end_date=dates.group(2).strip() if dates else None,
            description="\n".join(line for _, line in lines[:5])[:1000],
            confidence=0.85 if dates else 0.65,
        )
    ]


def parse_resume_pdf(
    pdf_bytes: bytes,
    db: Session,
    settings: Settings,
) -> ParsedResumeResult | None:
    pages = extract_pdf_pages(pdf_bytes)
    plain_text = "\n\n".join(p.text for p in pages if p.text).strip()
    non_ws_count = len(re.sub(r"\s+", "", plain_text))

    # Scanned/image-only PDF detection
    if non_ws_count < 30:
        return None

    sections = _split_sections(pages)
    header_lines = [line for _, line in sections.get("header", [])]
    headline = header_lines[1] if len(header_lines) > 1 else (header_lines[0] if header_lines else None)
    summary_lines = [line for _, line in sections.get("summary", [])]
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

    # Optional provider-agnostic LLM disambiguation (schema-validated, untrusted data boundary)
    llm = get_llm_adapter(settings)
    llm_result: dict[str, Any] = llm.complete_json(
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
    if isinstance(llm_result.get("normalized_headline"), str) and llm_result["normalized_headline"].strip():
        headline = llm_result["normalized_headline"].strip()[:255]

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
