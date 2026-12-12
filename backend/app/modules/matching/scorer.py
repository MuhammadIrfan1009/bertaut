from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.modules.matching.jd_parser import ParsedJobDescription, ParsedSkillRequirement
from app.modules.matching.schemas import KeywordMatchItem
from app.modules.resume.schemas import StructuredResumeContent

WEIGHT_SKILL_ALIGNMENT = 0.40
WEIGHT_EXPERIENCE_RELEVANCE = 0.30
WEIGHT_ROLE_REQUIREMENTS = 0.20
WEIGHT_PREFERENCES = 0.10

STOPWORDS = frozenset(
    {
        "and",
        "the",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "your",
        "will",
        "have",
        "dan",
        "yang",
        "untuk",
        "dengan",
        "dalam",
        "pada",
        "atau",
        "dari",
        "serta",
        "secara",
        "menjadi",
        "memiliki",
        "mampu",
    }
)


@dataclass
class ComputedDimension:
    dimension: str
    weight: float
    score: int | None
    evidence: list[dict[str, Any]]
    explanation: str


@dataclass
class ComputedFinding:
    finding_type: str
    label: str
    status: str  # "matched" | "partial" | "not_found_in_resume" | "unclear"
    evidence_text: str | None
    source_reference: dict[str, Any] | None


@dataclass
class ScoringOutput:
    score_numeric: int | None
    confidence_numeric: float
    data_coverage: float
    insufficient_information: bool
    insufficient_reason: str | None
    dimensions: list[ComputedDimension] = field(default_factory=list)
    findings: list[ComputedFinding] = field(default_factory=list)
    required_keywords: list[KeywordMatchItem] = field(default_factory=list)
    preferred_keywords: list[KeywordMatchItem] = field(default_factory=list)


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-zA-Z0-9+#./-]{3,}", text.lower())
    return {t for t in tokens if t not in STOPWORDS}


def _evaluate_skill_requirement(
    req: ParsedSkillRequirement,
    resume_skill_map: dict[str, dict[str, Any]],
    resume_categories: dict[str, list[str]],
    resume_plain_lower: str,
) -> tuple[ComputedFinding, KeywordMatchItem, float]:
    canon_key = req.canonical_name.lower()
    if canon_key in resume_skill_map:
        sk_info = resume_skill_map[canon_key]
        evidence_txt = sk_info.get("evidence_text") or f"Tercantum skill '{sk_info['name']}' di CV"
        section = sk_info.get("evidence_section") or "skills"
        return (
            ComputedFinding(
                finding_type=f"{req.importance}_skill",
                label=req.canonical_name,
                status="matched",
                evidence_text=evidence_txt,
                source_reference={"section": section},
            ),
            KeywordMatchItem(
                keyword=req.matched_term,
                canonical_name=req.canonical_name,
                match_type="exact",
                evidence_location=section,
                suggested_placement=None,
            ),
            1.0,
        )

    # Fallback check in full resume text
    if re.search(rf"(?<!\w){re.escape(req.canonical_name.lower())}(?!\w)", resume_plain_lower):
        return (
            ComputedFinding(
                finding_type=f"{req.importance}_skill",
                label=req.canonical_name,
                status="matched",
                evidence_text=f"Disebutkan '{req.canonical_name}' dalam teks CV",
                source_reference={"section": "document"},
            ),
            KeywordMatchItem(
                keyword=req.matched_term,
                canonical_name=req.canonical_name,
                match_type="exact",
                evidence_location="document",
                suggested_placement=None,
            ),
            1.0,
        )

    # Related skill in same category -> partial / semantic supporting evidence
    related = resume_categories.get(req.category, [])
    if related:
        related_label = ", ".join(related[:2])
        return (
            ComputedFinding(
                finding_type=f"{req.importance}_skill",
                label=req.canonical_name,
                status="partial",
                evidence_text=(
                    f"Tidak ditemukan '{req.canonical_name}' secara eksplisit, "
                    f"tetapi terdapat skill serumpun ({related_label}) di CV."
                ),
                source_reference={"section": "skills", "related_skills": related[:2]},
            ),
            KeywordMatchItem(
                keyword=req.matched_term,
                canonical_name=req.canonical_name,
                match_type="semantic",
                evidence_location="skills",
                suggested_placement="skills / experience",
            ),
            0.45,
        )

    return (
        ComputedFinding(
            finding_type=f"{req.importance}_skill",
            label=req.canonical_name,
            status="not_found_in_resume",
            evidence_text=f"Belum ditemukan bukti '{req.canonical_name}' di CV.",
            source_reference=None,
        ),
        KeywordMatchItem(
            keyword=req.matched_term,
            canonical_name=req.canonical_name,
            match_type="missing",
            evidence_location=None,
            suggested_placement="skills / experience (jika memang dimiliki)",
        ),
        0.0,
    )


def score_resume_against_jd(
    *,
    resume_content: StructuredResumeContent,
    resume_plain_text: str,
    jd: ParsedJobDescription,
    skill_category_map: dict[str, str],
) -> ScoringOutput:
    plain_len = len(re.sub(r"\s+", "", resume_plain_text))
    jd_len = len(re.sub(r"\s+", "", jd.cleaned_text))
    has_resume_substance = (
        plain_len >= 40
        or len(resume_content.experiences) > 0
        or len(resume_content.skills) >= 2
    )
    has_jd_substance = jd_len >= 40 and (
        len(jd.required_skills) > 0
        or len(jd.preferred_skills) > 0
        or len(jd.responsibilities) > 0
        or len(_tokenize(jd.cleaned_text)) >= 6
    )

    if not has_resume_substance or not has_jd_substance:
        reasons: list[str] = []
        if not has_resume_substance:
            reasons.append("isi CV terlalu singkat atau belum memiliki pengalaman/skill")
        if not has_jd_substance:
            reasons.append("deskripsi pekerjaan belum cukup rinci untuk dievaluasi")
        return ScoringOutput(
            score_numeric=None,
            confidence_numeric=0.25,
            data_coverage=0.2,
            insufficient_information=True,
            insufficient_reason=(
                "Informasi belum cukup untuk menghitung skor keselarasan secara adil: "
                + "; ".join(reasons)
                + "."
            ),
            dimensions=[
                ComputedDimension("skill_alignment", WEIGHT_SKILL_ALIGNMENT, None, [], "Informasi belum cukup."),
                ComputedDimension("experience_relevance", WEIGHT_EXPERIENCE_RELEVANCE, None, [], "Informasi belum cukup."),
                ComputedDimension("role_requirements", WEIGHT_ROLE_REQUIREMENTS, None, [], "Informasi belum cukup."),
                ComputedDimension("preferences", WEIGHT_PREFERENCES, None, [], "Informasi belum cukup."),
            ],
            findings=[
                ComputedFinding(
                    finding_type="experience",
                    label="Kelengkapan informasi CV & JD",
                    status="unclear",
                    evidence_text="Data masukan belum memadai untuk menyimpulkan kecocokan.",
                    source_reference=None,
                )
            ],
        )

    # Build lookup of resume skills keyed by canonical/lowercase
    resume_skill_map: dict[str, dict[str, Any]] = {}
    resume_categories: dict[str, list[str]] = {}
    for sk in resume_content.skills:
        canon = (sk.canonical_name or sk.name).strip()
        key = canon.lower()
        resume_skill_map[key] = {
            "name": canon,
            "evidence_text": sk.evidence_text,
            "evidence_section": sk.evidence_section,
        }
        cat = skill_category_map.get(key)
        if cat:
            resume_categories.setdefault(cat, []).append(canon)

    resume_plain_lower = resume_plain_text.lower()
    findings: list[ComputedFinding] = []
    req_keywords: list[KeywordMatchItem] = []
    pref_keywords: list[KeywordMatchItem] = []

    # 1. Skill alignment (40%)
    weighted_sum = 0.0
    total_weight = 0.0
    skill_evidence: list[dict[str, Any]] = []

    for req in jd.required_skills:
        finding, kw, pts = _evaluate_skill_requirement(
            req, resume_skill_map, resume_categories, resume_plain_lower
        )
        findings.append(finding)
        req_keywords.append(kw)
        weighted_sum += pts * 2.0
        total_weight += 2.0
        skill_evidence.append({"skill": req.canonical_name, "status": finding.status, "importance": "required"})

    for pref in jd.preferred_skills:
        finding, kw, pts = _evaluate_skill_requirement(
            pref, resume_skill_map, resume_categories, resume_plain_lower
        )
        findings.append(finding)
        pref_keywords.append(kw)
        weighted_sum += pts * 1.0
        total_weight += 1.0
        skill_evidence.append({"skill": pref.canonical_name, "status": finding.status, "importance": "preferred"})

    if total_weight > 0:
        skill_score = round((weighted_sum / total_weight) * 100)
        skill_expl = (
            f"Evaluasi {len(jd.required_skills)} skill wajib dan {len(jd.preferred_skills)} skill tambahan "
            f"berdasarkan bukti di CV."
        )
    else:
        # Fallback lexical overlap when JD lists domain terms outside seed taxonomy
        jd_tokens = _tokenize(jd.cleaned_text)
        res_tokens = _tokenize(resume_plain_text)
        overlap = len(jd_tokens & res_tokens)
        skill_score = min(85, max(35, round((overlap / max(1, len(jd_tokens))) * 160)))
        skill_expl = "Tidak ada skill taksonomi spesifik terdeteksi di JD; skor dihitung dari kesamaan kata kunci."

    # 2. Experience relevance (30%)
    exp_texts = " ".join(
        f"{e.role_title} {e.company} {e.description} {' '.join(e.achievements)}"
        for e in resume_content.experiences
    )
    if resume_content.summary:
        exp_texts = f"{resume_content.headline or ''} {resume_content.summary} {exp_texts}"

    exp_tokens = _tokenize(exp_texts)
    target_tokens = _tokenize(f"{jd.title} {' '.join(jd.responsibilities)} {jd.cleaned_text[:1000]}")
    title_tokens = _tokenize(jd.title)

    title_overlap = len(title_tokens & exp_tokens) / max(1, len(title_tokens))
    body_overlap = len(target_tokens & exp_tokens) / max(1, min(25, len(target_tokens)))

    if not resume_content.experiences and not resume_content.summary:
        exp_score = 25
        exp_status = "not_found_in_resume"
        exp_expl = "Belum ditemukan bagian pengalaman kerja terstruktur di CV."
    else:
        raw_exp = (title_overlap * 0.45 + min(1.0, body_overlap * 1.8) * 0.55) * 100
        exp_score = max(20, min(98, round(raw_exp)))
        exp_status = "matched" if exp_score >= 65 else "partial"
        exp_expl = (
            f"Membandingkan {len(resume_content.experiences)} entri pengalaman dan ringkasan CV "
            f"terhadap peran '{jd.title}'."
        )

    findings.append(
        ComputedFinding(
            finding_type="experience",
            label=f"Relevansi pengalaman untuk {jd.title}",
            status=exp_status,
            evidence_text=exp_expl,
            source_reference={"section": "experience", "entries": len(resume_content.experiences)},
        )
    )

    # 3. Role requirements (20%) — seniority/years & education
    role_checks = 0
    role_points = 0.0
    if jd.min_years_experience is not None:
        role_checks += 1
        exp_count = len(resume_content.experiences)
        # Approximate experience depth conservatively without overclaiming
        if exp_count >= max(1, jd.min_years_experience // 2):
            role_points += 1.0 if exp_count >= jd.min_years_experience else 0.7
            findings.append(
                ComputedFinding(
                    finding_type="experience",
                    label=f"Pengalaman minimal {jd.min_years_experience} tahun",
                    status="partial" if exp_count < jd.min_years_experience else "matched",
                    evidence_text=f"Terdapat {exp_count} entri pengalaman kerja pada CV; pastikan durasi total jelas.",
                    source_reference={"section": "experience"},
                )
            )
        else:
            role_points += 0.3
            findings.append(
                ComputedFinding(
                    finding_type="experience",
                    label=f"Pengalaman minimal {jd.min_years_experience} tahun",
                    status="unclear",
                    evidence_text="Durasi tahun pengalaman perlu dikonfirmasi dari tanggal kerja.",
                    source_reference={"section": "experience"},
                )
            )

    if jd.education_requirements:
        role_checks += 1
        if resume_content.educations:
            edu_text = " ".join(
                f"{ed.institution} {ed.degree or ''} {ed.field or ''}".lower()
                for ed in resume_content.educations
            )
            matched_edu = any(req.lower() in edu_text for req in jd.education_requirements)
            role_points += 1.0 if matched_edu else 0.65
            findings.append(
                ComputedFinding(
                    finding_type="education",
                    label=f"Kualifikasi pendidikan ({', '.join(jd.education_requirements[:2])})",
                    status="matched" if matched_edu else "partial",
                    evidence_text=resume_content.educations[0].institution,
                    source_reference={"section": "education"},
                )
            )
        else:
            role_points += 0.2
            findings.append(
                ComputedFinding(
                    finding_type="education",
                    label=f"Kualifikasi pendidikan ({', '.join(jd.education_requirements[:2])})",
                    status="not_found_in_resume",
                    evidence_text="Bagian pendidikan tidak ditemukan di CV.",
                    source_reference=None,
                )
            )

    if role_checks == 0:
        role_score = 75
        role_expl = "JD tidak mencantumkan syarat tahun pengalaman atau gelar pendidikan spesifik."
    else:
        role_score = round((role_points / role_checks) * 100)
        role_expl = "Evaluasi persyaratan tahun pengalaman dan pendidikan yang disebut di JD."

    # 4. Preferences (10%)
    pref_checks = 0
    pref_points = 0.0
    if jd.location and resume_content.location:
        pref_checks += 1
        loc_match = jd.location.lower() in resume_content.location.lower() or resume_content.location.lower() in jd.location.lower()
        pref_points += 1.0 if loc_match else 0.5
    if jd.work_mode:
        pref_checks += 1
        pref_points += 0.85 if jd.work_mode == "remote" else 0.75

    if pref_checks == 0:
        pref_score = 80
        pref_expl = "Preferensi lokasi/mode kerja bersifat opsional atau tidak dibatasi."
    else:
        pref_score = round((pref_points / pref_checks) * 100)
        pref_expl = "Kesesuaian lokasi atau mode kerja berdasarkan data yang tersedia."

    dimensions = [
        ComputedDimension("skill_alignment", WEIGHT_SKILL_ALIGNMENT, skill_score, skill_evidence, skill_expl),
        ComputedDimension("experience_relevance", WEIGHT_EXPERIENCE_RELEVANCE, exp_score, [], exp_expl),
        ComputedDimension("role_requirements", WEIGHT_ROLE_REQUIREMENTS, role_score, [], role_expl),
        ComputedDimension("preferences", WEIGHT_PREFERENCES, pref_score, [], pref_expl),
    ]

    overall_score = round(
        skill_score * WEIGHT_SKILL_ALIGNMENT
        + exp_score * WEIGHT_EXPERIENCE_RELEVANCE
        + role_score * WEIGHT_ROLE_REQUIREMENTS
        + pref_score * WEIGHT_PREFERENCES
    )
    overall_score = max(0, min(100, overall_score))

    coverage_signals = [
        1.0 if resume_content.experiences else 0.2,
        1.0 if resume_content.skills else 0.2,
        1.0 if resume_content.educations else 0.4,
        1.0 if (jd.required_skills or jd.preferred_skills) else 0.4,
    ]
    data_coverage = round(sum(coverage_signals) / len(coverage_signals), 2)
    confidence = round(min(0.95, 0.45 + data_coverage * 0.50), 2)

    return ScoringOutput(
        score_numeric=overall_score,
        confidence_numeric=confidence,
        data_coverage=data_coverage,
        insufficient_information=False,
        insufficient_reason=None,
        dimensions=dimensions,
        findings=findings,
        required_keywords=req_keywords,
        preferred_keywords=pref_keywords,
    )
