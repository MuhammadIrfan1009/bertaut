from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Protocol
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import BaseModel


class NormalizedJobPayload(BaseModel):
    external_job_id: str
    canonical_url: str
    title: str
    company_name: str
    location: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    currency: str | None = None
    description_text: str
    published_at: datetime | None = None
    expires_at: datetime | None = None


class JobProviderAdapter(Protocol):
    adapter_key: str
    provider_name: str
    terms_url: str | None
    api_base_url: str | None

    def search_jobs(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]: ...
    def get_job(self, external_id: str) -> dict[str, Any] | None: ...
    def normalize_job(self, payload: dict[str, Any]) -> NormalizedJobPayload: ...


def normalize_canonical_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    # Strip tracking params (utm_*, ref, fbclid) for reliable deduplication
    clean_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query)
        if not k.lower().startswith("utm_") and k.lower() not in {"ref", "fbclid", "gclid"}
    ]
    return urlunparse(
        (
            parsed.scheme.lower() or "https",
            parsed.netloc.lower(),
            parsed.path.rstrip("/") or "/",
            "",
            urlencode(clean_query),
            "",
        )
    )


class ProviderUnavailableError(RuntimeError):
    pass


class MockIndonesiaJobProvider:
    """Compliant mock adapter + Indonesia fixture dataset until a production API is approved."""

    adapter_key = "mock_indonesia"
    provider_name = "Karier Nusantara (Mock Feed)"
    terms_url = "https://example.org/bertaut-mock-provider-terms"
    api_base_url = None

    def __init__(self, simulate_down: bool = False) -> None:
        self.simulate_down = simulate_down

    def _fixtures(self) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc)
        return [
            {
                "id": "mock-be-001",
                "url": "https://careers.example.id/jobs/mock-be-001?utm_source=feed",
                "title": "Junior Backend Engineer (Python)",
                "company": "PT Nusantara Digital",
                "location": "Jakarta",
                "work_mode": "hybrid",
                "employment_type": "full-time",
                "salary_min": 9000000,
                "salary_max": 14000000,
                "currency": "IDR",
                "published_at": now - timedelta(days=3),
                "expires_at": now + timedelta(days=25),
                "description": (
                    "Responsibilities:\n"
                    "- Membangun REST API menggunakan Python dan FastAPI.\n"
                    "- Mengelola skema database PostgreSQL dan migrasi.\n"
                    "Requirements:\n"
                    "- Pengalaman minimal 1 tahun dengan Python, FastAPI, SQL, dan PostgreSQL.\n"
                    "- Terbiasa menggunakan Git dan Docker.\n"
                    "Preferred:\n"
                    "- Nilai tambah jika memahami Redis dan CI/CD.\n"
                ),
            },
            {
                "id": "mock-da-002",
                "url": "https://careers.example.id/jobs/mock-da-002",
                "title": "Data Analyst",
                "company": "PT Retailindo Analitik",
                "location": "Jakarta",
                "work_mode": "onsite",
                "employment_type": "full-time",
                "salary_min": 8000000,
                "salary_max": 12000000,
                "currency": "IDR",
                "published_at": now - timedelta(days=5),
                "expires_at": now + timedelta(days=20),
                "description": (
                    "Responsibilities:\n"
                    "- Melakukan analisis data transaksi dan membuat dashboard KPI.\n"
                    "Requirements:\n"
                    "- Menguasai SQL, Python (Pandas), dan Microsoft Excel.\n"
                    "- Mampu membuat visualisasi data dengan Power BI atau Tableau.\n"
                    "- Komunikasi yang baik dengan tim bisnis.\n"
                    "Preferred:\n"
                    "- Memahami Statistics dan A/B Testing.\n"
                ),
            },
            {
                "id": "mock-fe-003",
                "url": "https://careers.example.id/jobs/mock-fe-003",
                "title": "Frontend Engineer (Next.js)",
                "company": "Studio Kreasi Web",
                "location": "Bandung",
                "work_mode": "remote",
                "employment_type": "full-time",
                "salary_min": None,
                "salary_max": None,
                "currency": None,
                "published_at": now - timedelta(days=2),
                "expires_at": now + timedelta(days=30),
                "description": (
                    "Requirements:\n"
                    "- Mahir TypeScript, React, Next.js, dan Tailwind CSS.\n"
                    "- Memahami integrasi REST API dan Git.\n"
                    "- Minimal 1 tahun pengalaman membangun aplikasi web responsif.\n"
                    "Preferred:\n"
                    "- Pengalaman dengan Automated Testing (Jest).\n"
                ),
            },
            {
                "id": "mock-pm-004",
                "url": "https://careers.example.id/jobs/mock-pm-004",
                "title": "Associate Product Manager",
                "company": "Fintech Bersama",
                "location": "Jakarta",
                "work_mode": "hybrid",
                "employment_type": "full-time",
                "salary_min": 10000000,
                "salary_max": 15000000,
                "currency": "IDR",
                "published_at": now - timedelta(days=7),
                "expires_at": now + timedelta(days=18),
                "description": (
                    "Requirements:\n"
                    "- Pengalaman Product Management atau Agile/Scrum minimal 1 tahun.\n"
                    "- Kemampuan komunikasi, pemecahan masalah, dan kerja tim lintas fungsi.\n"
                    "- Pendidikan minimal S1 semua jurusan.\n"
                    "Preferred:\n"
                    "- Memahami SQL dan dasar UI/UX Design (Figma).\n"
                ),
            },
            {
                "id": "mock-intern-005",
                "url": "https://careers.example.id/jobs/mock-intern-005",
                "title": "Software Engineering Intern",
                "company": "EduTech Indonesia",
                "location": "Yogyakarta",
                "work_mode": "remote",
                "employment_type": "internship",
                "salary_min": 2500000,
                "salary_max": 3500000,
                "currency": "IDR",
                "published_at": now - timedelta(days=1),
                "expires_at": now + timedelta(days=14),
                "description": (
                    "Requirements:\n"
                    "- Mahasiswa tingkat akhir atau fresh graduate Ilmu Komputer / Informatika.\n"
                    "- Menguasai dasar Python atau JavaScript, Git, dan SQL.\n"
                    "- Mampu berkomunikasi dalam Bahasa Indonesia dan Bahasa Inggris.\n"
                ),
            },
            {
                "id": "mock-stale-006",
                "url": "https://careers.example.id/jobs/mock-stale-006",
                "title": "DevOps Engineer (Listing Lama)",
                "company": "PT Infrastruktur Awan",
                "location": "Surabaya",
                "work_mode": "onsite",
                "employment_type": "full-time",
                "salary_min": None,
                "salary_max": None,
                "currency": None,
                "published_at": now - timedelta(days=60),
                "expires_at": now - timedelta(days=2),
                "description": (
                    "Requirements:\n"
                    "- Pengalaman dengan Docker, Kubernetes, AWS, dan CI/CD minimal 3 tahun.\n"
                ),
            },
        ]

    def search_jobs(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        if self.simulate_down:
            raise ProviderUnavailableError("Mock job provider sedang tidak tersedia.")
        items = self._fixtures()
        if not filters:
            return items
        q = str(filters.get("q") or "").strip().lower()
        loc = str(filters.get("location") or "").strip().lower()
        wm = str(filters.get("work_mode") or "").strip().lower()
        et = str(filters.get("employment_type") or "").strip().lower()

        filtered: list[dict[str, Any]] = []
        for item in items:
            if q and q not in item["title"].lower() and q not in item["description"].lower() and q not in item["company"].lower():
                continue
            if loc and loc not in (item.get("location") or "").lower():
                continue
            if wm and wm != (item.get("work_mode") or "").lower():
                continue
            if et and et != (item.get("employment_type") or "").lower():
                continue
            filtered.append(item)
        return filtered

    def get_job(self, external_id: str) -> dict[str, Any] | None:
        if self.simulate_down:
            raise ProviderUnavailableError("Mock job provider sedang tidak tersedia.")
        for item in self._fixtures():
            if item["id"] == external_id:
                return item
        return None

    def normalize_job(self, payload: dict[str, Any]) -> NormalizedJobPayload:
        # Never invent missing salary, location, or dates
        return NormalizedJobPayload(
            external_job_id=str(payload["id"]),
            canonical_url=normalize_canonical_url(str(payload["url"])),
            title=str(payload["title"]).strip(),
            company_name=str(payload["company"]).strip(),
            location=payload.get("location"),
            work_mode=payload.get("work_mode"),
            employment_type=payload.get("employment_type"),
            salary_min=payload.get("salary_min"),
            salary_max=payload.get("salary_max"),
            currency=payload.get("currency"),
            description_text=str(payload["description"]).strip(),
            published_at=payload.get("published_at"),
            expires_at=payload.get("expires_at"),
        )
