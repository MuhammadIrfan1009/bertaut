from __future__ import annotations

import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.integrations.llm import get_llm_adapter
from app.modules.matching.service import validate_recommendations_with_stats

SYNTHETIC_CASES = [
    {
        "id": "fresh-grad-be-id",
        "headline": "Fresh Graduate Informatika",
        "summary": "Lulusan S1 Informatika dengan proyek skripsi REST API menggunakan Python dan FastAPI.",
        "plain_text": "Python FastAPI SQL Git S1 Informatika REST API",
        "findings": {
            "matched": [{"label": "Python", "finding_type": "required_skill", "evidence_text": "Skills: Python"}],
            "partial": [{"label": "PostgreSQL", "finding_type": "required_skill", "evidence_text": "Terdapat SQL"}],
            "not_found_in_resume": [{"label": "Docker", "finding_type": "required_skill", "evidence_text": "JD: Docker"}],
            "unclear": [],
        },
        "score": 68,
    },
    {
        "id": "career-switcher-da",
        "headline": "Staff Administrasi ke Data Analyst",
        "summary": "Berpengalaman mengolah laporan operasional bulanan dengan Microsoft Excel dan SQL dasar.",
        "plain_text": "Microsoft Excel SQL Komunikasi Administrasi",
        "findings": {
            "matched": [{"label": "Microsoft Excel", "finding_type": "required_skill", "evidence_text": "Excel"}],
            "partial": [{"label": "Data Analysis", "finding_type": "required_skill", "evidence_text": "laporan operasional"}],
            "not_found_in_resume": [{"label": "Power BI", "finding_type": "preferred_skill", "evidence_text": "JD: Power BI"}],
            "unclear": [],
        },
        "score": 54,
    },
    {
        "id": "senior-fullstack-en",
        "headline": "Senior Fullstack Engineer",
        "summary": "5 years building TypeScript Next.js and Python FastAPI applications on AWS.",
        "plain_text": "TypeScript React Next.js Python FastAPI PostgreSQL Docker AWS",
        "findings": {
            "matched": [
                {"label": "TypeScript", "finding_type": "required_skill", "evidence_text": "TypeScript"},
                {"label": "FastAPI", "finding_type": "required_skill", "evidence_text": "FastAPI"},
            ],
            "partial": [],
            "not_found_in_resume": [],
            "unclear": [],
        },
        "score": 91,
    },
]


def main() -> None:
    settings = get_settings()
    adapter = get_llm_adapter(settings)

    print("=== bertaut LLM Benchmark ===")
    print(f"Configured provider={settings.llm_provider}, active_adapter={adapter.provider_name}, model={adapter.model_name}")
    if adapter.provider_name == "stub":
        print("NOTE: Tidak ada API key LLM eksternal aktif; benchmark dijalankan menggunakan StubLLMAdapter.")

    latencies: list[float] = []
    total_calls = 0
    schema_failures = 0
    total_prompt_tokens = 0
    total_completion_tokens = 0

    for case in SYNTHETIC_CASES:
        # 1. Resume disambiguation call
        res_parse = adapter.complete_json_with_meta(
            system_instruction="Normalize resume headline if clearly stated. Never invent experience or skills.",
            untrusted_payload={
                "task": "disambiguate_resume",
                "headline": case["headline"],
                "summary": case["summary"],
            },
            schema_hint='{"normalized_headline": "string | null", "notes": ["string"]}',
        )
        total_calls += 1
        latencies.append(res_parse.latency_ms)
        total_prompt_tokens += res_parse.token_usage.get("prompt_tokens", 0)
        total_completion_tokens += res_parse.token_usage.get("completion_tokens", 0)
        parse_valid = (
            res_parse.status != "failed"
            and isinstance(res_parse.data, dict)
            and ("normalized_headline" in res_parse.data or "notes" in res_parse.data)
        )
        if not parse_valid:
            schema_failures += 1

        # 2. Recommendation explanation call
        res_rec = adapter.complete_json_with_meta(
            system_instruction=(
                "You are bertaut career analyst. Explain findings in Indonesian. "
                "Never change numeric scores. Distinguish wording_improvement from "
                "new_claim_requires_confirmation."
            ),
            untrusted_payload={
                "task": "explain_analysis",
                "score": case["score"],
                "insufficient_information": False,
                "findings": case["findings"],
            },
            schema_hint='{"recommendations": [{"id": "str", "type": "str", "title": "str", "suggestion": "str"}]}',
        )
        total_calls += 1
        latencies.append(res_rec.latency_ms)
        total_prompt_tokens += res_rec.token_usage.get("prompt_tokens", 0)
        total_completion_tokens += res_rec.token_usage.get("completion_tokens", 0)

        raw_recs = res_rec.data.get("recommendations") if isinstance(res_rec.data, dict) else None
        validated_recs, invalid_cnt = validate_recommendations_with_stats(
            raw_recs, case["plain_text"]
        )
        if res_rec.status == "failed" or raw_recs is None or invalid_cnt > 0:
            schema_failures += 1

        print(
            f"- {case['id']}: parse_status={res_parse.status} ({res_parse.latency_ms}ms), "
            f"rec_status={res_rec.status} ({res_rec.latency_ms}ms), "
            f"recs_valid={len(validated_recs)}, "
            f"tokens={res_parse.token_usage.get('total_tokens', 0) + res_rec.token_usage.get('total_tokens', 0)}"
        )

    avg_lat = round(statistics.mean(latencies), 2) if latencies else 0.0
    max_lat = round(max(latencies), 2) if latencies else 0.0
    fail_rate = round((schema_failures / total_calls) * 100, 2) if total_calls else 0.0

    print("\n--- Ringkasan ---")
    print(f"Total calls       : {total_calls}")
    print(f"Avg latency (ms)  : {avg_lat}")
    print(f"Max latency (ms)  : {max_lat}")
    print(f"Schema fail count : {schema_failures} ({fail_rate}%)")
    print(
        f"Total tokens      : prompt={total_prompt_tokens}, "
        f"completion={total_completion_tokens}, total={total_prompt_tokens + total_completion_tokens}"
    )


if __name__ == "__main__":
    main()
