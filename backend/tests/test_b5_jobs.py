from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.jobs.adapter import MockIndonesiaJobProvider, normalize_canonical_url
from app.modules.jobs.models import Job
from app.modules.jobs.service import ingest_jobs_from_adapter, search_indexed_jobs


def _create_guest(client: TestClient) -> dict:
    resp = client.post("/api/v1/guest-sessions", json={"consent_accepted": True})
    assert resp.status_code == 201
    return resp.json()


def test_job_search_filters_stale_and_external_links(client: TestClient) -> None:
    # Default search excludes stale jobs
    resp = client.get("/api/v1/jobs")
    assert resp.status_code == 200
    data = resp.json()
    assert data["provider_status"] == "ok"
    assert data["total"] == 5
    assert all(not item["is_stale"] for item in data["items"])
    assert len(data["external_search_links"]) >= 2

    # Include stale reveals expired job
    resp_stale = client.get("/api/v1/jobs?include_stale=true")
    assert resp_stale.status_code == 200
    assert resp_stale.json()["total"] == 6
    assert any(item["is_stale"] for item in resp_stale.json()["items"])

    # Filter by work_mode & location
    filtered = client.get("/api/v1/jobs?work_mode=remote&location=Bandung")
    assert filtered.status_code == 200
    items = filtered.json()["items"]
    assert len(items) == 1
    assert items[0]["title"] == "Frontend Engineer (Next.js)"
    # Never invents missing salary
    assert items[0]["salary_min"] is None
    assert items[0]["salary_max"] is None


def test_job_deduplication_and_provider_down_graceful_fallback(db_session: Session) -> None:
    adapter = MockIndonesiaJobProvider()
    count1, status1, _ = ingest_jobs_from_adapter(db_session, adapter)
    assert status1 == "ok"
    assert count1 == 6

    # Re-ingest same provider -> updates last_seen_at without duplicating rows
    count2, status2, _ = ingest_jobs_from_adapter(db_session, adapter)
    assert status2 == "ok"
    assert count2 == 6
    assert db_session.query(Job).count() == 6

    # URL normalization strips UTM parameters
    assert normalize_canonical_url(
        "https://careers.example.id/jobs/mock-be-001/?utm_source=feed&ref=x"
    ) == "https://careers.example.id/jobs/mock-be-001"

    # Simulated outage still serves cached DB jobs cleanly with provider_status="degraded"
    down_adapter = MockIndonesiaJobProvider(simulate_down=True)
    res = search_indexed_jobs(db_session, sync=True, adapter=down_adapter)
    assert res.provider_status == "degraded"
    assert res.provider_message is not None
    assert res.total == 5


def test_job_detail_and_match_against_resume(client: TestClient) -> None:
    jobs_resp = client.get("/api/v1/jobs?q=Backend")
    assert jobs_resp.status_code == 200
    job_id = jobs_resp.json()["items"][0]["job_id"]

    detail = client.get(f"/api/v1/jobs/{job_id}")
    assert detail.status_code == 200
    detail_json = detail.json()
    assert detail_json["provider"]["adapter_key"] == "mock_indonesia"
    assert "utm_source" not in detail_json["canonical_url"]
    assert len(detail_json["requirements"]) >= 2

    guest = _create_guest(client)
    headers = {"Authorization": f"Bearer {guest['session_token']}"}
    manual = client.post(
        "/api/v1/resumes/manual",
        headers=headers,
        json={
            "title": "CV Backend",
            "structured_content": {
                "headline": "Backend Engineer",
                "summary": "Python FastAPI PostgreSQL developer.",
                "skills": [{"name": "Python"}, {"name": "FastAPI"}, {"name": "PostgreSQL"}],
                "experiences": [
                    {
                        "role_title": "Backend Engineer",
                        "company": "PT Contoh",
                        "description": "Built REST APIs with FastAPI and PostgreSQL",
                    }
                ],
            },
        },
    )
    assert manual.status_code == 201

    match_resp = client.post(f"/api/v1/jobs/{job_id}/match", headers=headers, json={})
    assert match_resp.status_code == 202
    analysis_id = match_resp.json()["analysis_id"]

    analysis = client.get(f"/api/v1/analyses/{analysis_id}", headers=headers)
    assert analysis.status_code == 200
    body = analysis.json()
    assert body["status"] == "completed"
    assert 55 <= body["score"] <= 95
    assert body["job_snapshot"]["job_id"] == job_id
