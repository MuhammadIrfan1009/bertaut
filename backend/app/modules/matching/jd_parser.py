from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.modules.matching.models import Skill

PREFERRED_HEADER_RE = re.compile(
    r"^(preferred|nice\s+to\s+have|plus|bonus|nilai\s+tambah|diutamakan|kualifikasi\s+tambahan)\b",
    re.I,
)
REQUIRED_HEADER_RE = re.compile(
    r"^(requirements|required|qualifications|must\s+have|kualifikasi(\s+wajib)?|persyaratan)\b",
    re.I,
)
YEARS_RE = re.compile(r"(\d+)\s*\+?\s*(?:years?|yrs?|tahun)\b", re.I)
EDU_RE = re.compile(
    r"\b(bachelor(?:'s)?|master(?:'s)?|s1|s2|d3|sarjana|diploma|informatics|computer\s+science|ilmu\s+komputer)\b",
    re.I,
)


@dataclass
class ParsedSkillRequirement:
    canonical_name: str
    category: str
    matched_term: str
    importance: str  # "required" | "preferred"
    evidence_span: str


@dataclass
class ParsedJobDescription:
    title: str
    company: str | None
    cleaned_text: str
    required_skills: list[ParsedSkillRequirement] = field(default_factory=list)
    preferred_skills: list[ParsedSkillRequirement] = field(default_factory=list)
    min_years_experience: int | None = None
    education_requirements: list[str] = field(default_factory=list)
    responsibilities: list[str] = field(default_factory=list)
    work_mode: str | None = None
    location: str | None = None
    employment_type: str | None = None


def sanitize_jd_text(raw_text: str) -> str:
    """Clean control characters while treating JD strictly as untrusted data."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", raw_text)
    cleaned = re.sub(r"\r\n?", "\n", cleaned)
    return cleaned.strip()


def compile_skill_term_pattern(term: str) -> re.Pattern[str]:
    """Compile a case-insensitive boundary regex for a canonical skill or alias.

    For short alphanumeric aliases (e.g. 'js', 'ts', 'py', 'pg', 'ml'), disallow
    adjacent dots as well so dotted names like 'Next.js' or 'app.py' do not
    falsely trigger unrelated languages.
    """
    clean = term.strip().lower()
    escaped = re.escape(clean)
    if len(clean) <= 3 and clean.isalnum():
        return re.compile(rf"(?<![\w.]){escaped}(?![\w.])", re.I)
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.I)


def parse_job_description(
    *,
    title: str,
    description: str,
    company: str | None,
    location: str | None,
    work_mode: str | None,
    employment_type: str | None,
    db: Session,
) -> ParsedJobDescription:
    cleaned = sanitize_jd_text(description)
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]

    required_lines: list[str] = []
    preferred_lines: list[str] = []
    responsibility_lines: list[str] = []
    mode = "required"

    for line in lines:
        header_candidate = line.strip(":").strip("-").strip()
        if len(header_candidate) <= 45:
            if PREFERRED_HEADER_RE.match(header_candidate):
                mode = "preferred"
                continue
            if REQUIRED_HEADER_RE.match(header_candidate):
                mode = "required"
                continue
            if re.match(r"^(responsibilities|tanggung\s+jawab|job\s+desc)\b", header_candidate, re.I):
                mode = "responsibilities"
                continue

        if mode == "preferred":
            preferred_lines.append(line)
        elif mode == "responsibilities":
            responsibility_lines.append(re.sub(r"^[•\-*]\s*", "", line))
            required_lines.append(line)
        else:
            required_lines.append(line)

    req_text = "\n".join(required_lines).lower()
    pref_text = "\n".join(preferred_lines).lower()

    taxonomy = (
        db.query(Skill)
        .filter(Skill.is_active.is_(True))
        .order_by(Skill.canonical_name.asc())
        .all()
    )
    req_skills: list[ParsedSkillRequirement] = []
    pref_skills: list[ParsedSkillRequirement] = []
    seen_canonical: set[str] = set()

    for skill in taxonomy:
        terms = [skill.canonical_name] + list(skill.aliases or [])
        matched_in_req = None
        matched_in_pref = None

        for term in terms:
            t_clean = term.strip()
            if not t_clean:
                continue
            pat = compile_skill_term_pattern(t_clean)
            if not matched_in_req:
                m = pat.search(req_text)
                if m:
                    matched_in_req = (t_clean, req_text[max(0, m.start() - 25) : m.end() + 25].strip())
            if not matched_in_pref:
                m2 = pat.search(pref_text)
                if m2:
                    matched_in_pref = (
                        t_clean,
                        pref_text[max(0, m2.start() - 25) : m2.end() + 25].strip(),
                    )

        if matched_in_req and skill.canonical_name not in seen_canonical:
            seen_canonical.add(skill.canonical_name)
            req_skills.append(
                ParsedSkillRequirement(
                    canonical_name=skill.canonical_name,
                    category=skill.category,
                    matched_term=matched_in_req[0],
                    importance="required",
                    evidence_span=matched_in_req[1],
                )
            )
        elif matched_in_pref and skill.canonical_name not in seen_canonical:
            seen_canonical.add(skill.canonical_name)
            pref_skills.append(
                ParsedSkillRequirement(
                    canonical_name=skill.canonical_name,
                    category=skill.category,
                    matched_term=matched_in_pref[0],
                    importance="preferred",
                    evidence_span=matched_in_pref[1],
                )
            )

    years_matches = [int(m.group(1)) for m in YEARS_RE.finditer(cleaned)]
    min_years = min(years_matches) if years_matches else None

    edu_reqs = sorted({m.group(0).strip() for m in EDU_RE.finditer(cleaned)})

    inferred_work_mode = work_mode
    if not inferred_work_mode:
        lower_all = cleaned.lower()
        if "remote" in lower_all:
            inferred_work_mode = "remote"
        elif "hybrid" in lower_all:
            inferred_work_mode = "hybrid"
        elif "onsite" in lower_all or "on-site" in lower_all or "wfo" in lower_all:
            inferred_work_mode = "onsite"

    return ParsedJobDescription(
        title=title.strip(),
        company=company.strip() if company else None,
        cleaned_text=cleaned,
        required_skills=req_skills,
        preferred_skills=pref_skills,
        min_years_experience=min_years,
        education_requirements=edu_reqs,
        responsibilities=responsibility_lines[:15],
        work_mode=inferred_work_mode,
        location=location,
        employment_type=employment_type,
    )
