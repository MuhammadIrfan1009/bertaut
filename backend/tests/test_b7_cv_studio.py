from __future__ import annotations

import fitz
from fastapi.testclient import TestClient


def _register(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "display_name": "Siti"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_cv_studio_crud_tailor_optimize_and_selectable_pdf_export(client: TestClient) -> None:
    headers = _register(client, "studio@example.com")

    templates = client.get("/api/v1/cv-templates")
    assert templates.status_code == 200
    tpl_items = templates.json()["items"]
    assert len(tpl_items) == 3

    # Create CV document
    created = client.post(
        "/api/v1/cv-documents",
        headers=headers,
        json={
            "title": "CV Utama Siti",
            "template_id": tpl_items[0]["template_id"],
            "content": {
                "contact": {"full_name": "Siti Rahmawati", "email": "siti@example.com", "location": "Jakarta"},
                "headline": "Backend Engineer",
                "summary": "Pengembang backend dengan Python dan PostgreSQL.",
                "skills": ["Python", "PostgreSQL", "Git"],
                "experience": [
                    {
                        "role_title": "Backend Engineer",
                        "company": "PT Nusantara",
                        "start_date": "2023",
                        "is_current": True,
                        "description": "Membangun API layanan internal perusahaan",
                    }
                ],
                "education": [{"institution": "UI", "degree": "S1", "field": "Ilmu Komputer"}],
            },
        },
    )
    assert created.status_code == 201
    master_id = created.json()["document_id"]
    assert created.json()["version_no"] == 1

    # Reorder & update increments version_no
    updated_content = created.json()["content"]
    updated_content["section_order"] = ["skills", "summary", "experience", "education"]
    patched = client.patch(
        f"/api/v1/cv-documents/{master_id}",
        headers=headers,
        json={"content": updated_content, "template_id": tpl_items[1]["template_id"]},
    )
    assert patched.status_code == 200
    assert patched.json()["version_no"] == 2
    assert patched.json()["template_slug"] == "modern-minimal"

    # Optimize produces diff without mutating document
    jobs = client.get("/api/v1/jobs?q=Backend").json()["items"]
    backend_job_id = jobs[0]["job_id"]
    opt = client.post(
        f"/api/v1/cv-documents/{master_id}/optimize",
        headers=headers,
        json={"target_job_id": backend_job_id},
    )
    assert opt.status_code == 200
    suggestions = opt.json()["suggestions"]
    assert len(suggestions) >= 2
    # Missing required skills & metric prompts require explicit user confirmation
    assert any(s["requires_user_confirmation"] is True for s in suggestions)
    # Master CV remains untouched
    master_after_opt = client.get(f"/api/v1/cv-documents/{master_id}", headers=headers).json()
    assert master_after_opt["version_no"] == 2

    # Tailor creates a separate copy without overwriting master CV
    tailored = client.post(
        f"/api/v1/cv-documents/{master_id}/tailor",
        headers=headers,
        json={"target_job_id": backend_job_id},
    )
    assert tailored.status_code == 201
    tailored_id = tailored.json()["document_id"]
    assert tailored_id != master_id
    assert tailored.json()["status"] == "tailored"

    # Export PDF and verify selectable text via PyMuPDF
    exp = client.post(f"/api/v1/cv-documents/{master_id}/export", headers=headers)
    assert exp.status_code == 202
    dl = client.get(f"/api/v1/cv-documents/{master_id}/export/download", headers=headers)
    assert dl.status_code == 200
    pdf_resp = client.get(dl.json()["download_url"])
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"

    pdf_doc = fitz.open(stream=pdf_resp.content, filetype="pdf")
    extracted = "\n".join(p.get_text("text") for p in pdf_doc)
    pdf_doc.close()
    assert "Siti Rahmawati" in extracted
    assert "Backend Engineer" in extracted


def test_guest_cv_studio_limit(client: TestClient) -> None:
    guest = client.post("/api/v1/guest-sessions", json={"consent_accepted": True}).json()
    headers = {"Authorization": f"Bearer {guest['session_token']}"}
    for idx in range(2):
        r = client.post("/api/v1/cv-documents", headers=headers, json={"title": f"Draft {idx}"})
        assert r.status_code == 201
    blocked = client.post("/api/v1/cv-documents", headers=headers, json={"title": "Draft 3"})
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "GUEST_STUDIO_LIMIT_REACHED"
