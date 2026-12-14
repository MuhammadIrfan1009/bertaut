from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.modules.matching.jd_parser import parse_job_description
from app.modules.matching.models import Skill
from app.modules.matching.scorer import ScoringOutput, score_resume_against_jd
from app.modules.resume.parser import parse_resume_pdf
from app.modules.resume.schemas import StructuredResumeContent
from app.modules.resume.service import _build_plain_text

GOLDEN_PATH = Path(__file__).resolve().parents[1] / "tests" / "golden" / "pairs.json"


def build_two_column_pdf_bytes(spec: dict) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((30, 50), spec["name"])
    page.insert_text((30, 80), spec["summary_header"])
    page.insert_text((30, 100), spec["summary_text"])

    page.insert_text((30, 180), spec["left_edu_header"])
    for idx, line in enumerate(spec["left_edu_lines"]):
        page.insert_text((30, 200 + idx * 16), line)

    page.insert_text((30, 260), spec["left_skills_header"])
    for idx, line in enumerate(spec["left_skills_lines"]):
        page.insert_text((30, 280 + idx * 16), line)

    page.insert_text((260, 180), spec["right_exp_header"])
    for idx, line in enumerate(spec["right_exp_lines"]):
        page.insert_text((260, 200 + idx * 16), line)

    data = doc.tobytes()
    doc.close()
    return data


@dataclass
class PairEvalResult:
    pair_id: str
    category: str
    scoring_v1: ScoringOutput
    scoring_v2: ScoringOutput
    passed: bool
    failures: list[str]


def _check_expectations(pair: dict, scoring: ScoringOutput) -> list[str]:
    expect = pair["expect"]
    failures: list[str] = []

    if scoring.insufficient_information != expect["insufficient_information"]:
        failures.append(
            f"insufficient_information={scoring.insufficient_information} (expected {expect['insufficient_information']})"
        )

    if expect["insufficient_information"]:
        if scoring.score_numeric is not None:
            failures.append(f"expected score=None for insufficient info, got {scoring.score_numeric}")
    else:
        if scoring.score_numeric is None:
            failures.append("score_numeric is None unexpectedly")
        elif not (expect["min_score"] <= scoring.score_numeric <= expect["max_score"]):
            failures.append(
                f"score={scoring.score_numeric} outside [{expect['min_score']}, {expect['max_score']}]"
            )

    status_by_label: dict[str, str] = {f.label: f.status for f in scoring.findings}
    for req_m in expect.get("must_matched", []):
        if status_by_label.get(req_m) != "matched":
            failures.append(f"'{req_m}' status={status_by_label.get(req_m)} (expected matched)")

    for req_nf in expect.get("must_not_found", []):
        if status_by_label.get(req_nf) != "not_found_in_resume":
            failures.append(
                f"'{req_nf}' status={status_by_label.get(req_nf)} (expected not_found_in_resume)"
            )

    for forbid in expect.get("forbid_matched", []):
        if status_by_label.get(forbid) == "matched":
            failures.append(f"FALSE POSITIVE: '{forbid}' matched unexpectedly")

    return failures


def evaluate_pair(
    pair: dict,
    db,
    settings,
    skill_cat_map: dict[str, str],
    related_skills_map: dict[str, list[str]],
    skill_aliases_map: dict[str, list[str]],
) -> PairEvalResult:
    if pair.get("input_mode") == "two_column_pdf":
        pdf_bytes = build_two_column_pdf_bytes(pair["pdf_spec"])
        parsed_pdf = parse_resume_pdf(pdf_bytes, db, settings)
        assert parsed_pdf is not None, f"PDF parsing failed for {pair['id']}"
        resume_content = parsed_pdf.structured_content
        plain_text = parsed_pdf.plain_text
    else:
        resume_content = StructuredResumeContent(**pair["resume"])
        plain_text = _build_plain_text(resume_content)

    job = pair["job"]
    parsed_jd = parse_job_description(
        title=job["title"],
        description=job["description"],
        company=job.get("company"),
        location=job.get("location"),
        work_mode=job.get("work_mode"),
        employment_type=job.get("employment_type"),
        db=db,
    )
    scoring_v1 = score_resume_against_jd(
        resume_content=resume_content,
        resume_plain_text=plain_text,
        jd=parsed_jd,
        skill_category_map=skill_cat_map,
        related_skills_map=related_skills_map,
        skill_aliases_map=skill_aliases_map,
        score_version="v1",
    )
    scoring_v2 = score_resume_against_jd(
        resume_content=resume_content,
        resume_plain_text=plain_text,
        jd=parsed_jd,
        skill_category_map=skill_cat_map,
        related_skills_map=related_skills_map,
        skill_aliases_map=skill_aliases_map,
        score_version="v2",
    )
    failures = _check_expectations(pair, scoring_v2)

    return PairEvalResult(
        pair_id=pair["id"],
        category=pair["category"],
        scoring_v1=scoring_v1,
        scoring_v2=scoring_v2,
        passed=len(failures) == 0,
        failures=failures,
    )


def main() -> None:
    settings = get_settings()
    pairs = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))

    with SessionLocal() as db:
        active_skills = db.query(Skill).filter(Skill.is_active.is_(True)).all()
        skill_cat_map = {s.canonical_name.lower(): s.category for s in active_skills}
        related_skills_map = {
            s.canonical_name.lower(): list(s.related_skills or [])
            for s in active_skills
        }
        skill_aliases_map = {
            s.canonical_name.lower(): list(s.aliases or [])
            for s in active_skills
        }

        header = (
            f"{'ID':<40} | {'v1':>3} | {'v2':>3} | {'Conf':>4} | {'Dims(S/E/R/P)':<15} | "
            f"{'M/P/NF/U':<11} | {'Status(v2)'}"
        )
        print(header)
        print("-" * len(header))

        results: list[PairEvalResult] = []
        for pair in pairs:
            res = evaluate_pair(
                pair, db, settings, skill_cat_map, related_skills_map, skill_aliases_map
            )
            results.append(res)
            s1 = "-" if res.scoring_v1.score_numeric is None else str(res.scoring_v1.score_numeric)
            sc = res.scoring_v2
            s2 = "-" if sc.score_numeric is None else str(sc.score_numeric)
            dims_str = "/".join(
                "-" if d.score is None else str(d.score) for d in sc.dimensions
            )
            counts = {"matched": 0, "partial": 0, "not_found_in_resume": 0, "unclear": 0}
            for f in sc.findings:
                counts[f.status] = counts.get(f.status, 0) + 1
            counts_str = (
                f"{counts['matched']}/{counts['partial']}/"
                f"{counts['not_found_in_resume']}/{counts['unclear']}"
            )
            status_str = "LULUS" if res.passed else "GAGAL"
            print(
                f"{res.pair_id:<40} | {s1:>3} | {s2:>3} | {sc.confidence_numeric:>4.2f} | "
                f"{dims_str:<15} | {counts_str:<11} | {status_str}"
            )
            for fail in res.failures:
                print(f"    -> {fail}")

        passed_cnt = sum(1 for r in results if r.passed)
        print(f"\nRingkasan v2: {passed_cnt}/{len(results)} pasangan memenuhi seluruh ekspektasi.")


if __name__ == "__main__":
    main()
