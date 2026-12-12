from __future__ import annotations

import fitz
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.storage import get_storage
from app.modules.resume.models import Resume


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _register_user(client: TestClient, email: str, name: str = "Budi") -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "display_name": name,
            "career_stage": "job_seeker",
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_register_login_profile_and_cross_user_isolation(client: TestClient) -> None:
    _register_user(client, "usera@example.com", "User A")
    user_b = _register_user(client, "userb@example.com", "User B")

    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "usera@example.com", "password": "Password123!", "display_name": "Dup"},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "EMAIL_ALREADY_REGISTERED"

    # Login works
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "usera@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    headers_a = {"Authorization": f"Bearer {login.json()['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    # Profile update
    prof = client.patch(
        "/api/v1/account/profile",
        headers=headers_a,
        json={"headline": "Backend Engineer", "target_roles": ["Backend Engineer"]},
    )
    assert prof.status_code == 200
    assert prof.json()["career_profile"]["headline"] == "Backend Engineer"

    # User A creates resume; User B cannot read it
    r_a = client.post(
        "/api/v1/resumes/manual",
        headers=headers_a,
        json={
            "title": "CV Rahasia A",
            "structured_content": {"headline": "Dev", "skills": [{"name": "Python"}]},
        },
    )
    assert r_a.status_code == 201
    resume_id = r_a.json()["resume_id"]

    assert client.get(f"/api/v1/resumes/{resume_id}", headers=headers_b).status_code == 403

    # User A creates application; User B cannot update/delete it
    app_a = client.post(
        "/api/v1/applications",
        headers=headers_a,
        json={
            "company_snapshot": "PT Maju",
            "role_snapshot": "Backend Engineer",
            "status": "Interested",
        },
    )
    assert app_a.status_code == 201
    app_id = app_a.json()["application_id"]
    assert (
        client.patch(
            f"/api/v1/applications/{app_id}",
            headers=headers_b,
            json={"status": "Interview"},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/applications/{app_id}", headers=headers_b).status_code == 403

    # User A updates own application
    patched = client.patch(
        f"/api/v1/applications/{app_id}",
        headers=headers_a,
        json={"status": "Applied", "notes": "Kirim CV versi 2"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "Applied"


def test_guest_transfer_selective_consent_and_account_deletion(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    guest = client.post("/api/v1/guest-sessions", json={"consent_accepted": True}).json()
    g_headers = {"Authorization": f"Bearer {guest['session_token']}"}

    # Upload 2 guest resumes (one selected for transfer, one left behind)
    pdf = _make_pdf_bytes("Budi Santoso\nSummary\nPython FastAPI developer.")
    up1 = client.post(
        "/api/v1/resumes/upload",
        headers=g_headers,
        files={"file": ("cv1.pdf", pdf, "application/pdf")},
        data={"title": "CV Dipindah"},
    ).json()
    up2 = client.post(
        "/api/v1/resumes/manual",
        headers=g_headers,
        json={
            "title": "CV Ditinggal",
            "structured_content": {"headline": "Intern", "skills": [{"name": "SQL"}]},
        },
    ).json()

    user = _register_user(client, "transfer@example.com", "Budi")
    u_headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Missing explicit consent fails
    no_consent = client.post(
        "/api/v1/account/transfer-guest-data",
        headers=u_headers,
        json={
            "guest_session_token": guest["session_token"],
            "consent_confirmed": False,
            "resume_ids": [up1["resume_id"]],
        },
    )
    assert no_consent.status_code == 400
    assert no_consent.json()["code"] == "CONSENT_REQUIRED"

    # Selective transfer moves only up1
    ok = client.post(
        "/api/v1/account/transfer-guest-data",
        headers=u_headers,
        json={
            "guest_session_token": guest["session_token"],
            "consent_confirmed": True,
            "resume_ids": [up1["resume_id"]],
            "analysis_ids": [],
        },
    )
    assert ok.status_code == 200
    assert ok.json()["transferred_resume_ids"] == [up1["resume_id"]]

    ws = client.get("/api/v1/workspace", headers=u_headers).json()
    ws_resume_ids = [r["resume_id"] for r in ws["resumes"]]
    assert up1["resume_id"] in ws_resume_ids
    assert up2["resume_id"] not in ws_resume_ids

    # Save a job (account-only)
    jobs = client.get("/api/v1/jobs").json()["items"]
    job_id = jobs[0]["job_id"]
    assert client.post(f"/api/v1/jobs/{job_id}/save", headers=g_headers).status_code == 401
    saved = client.post(f"/api/v1/jobs/{job_id}/save", headers=u_headers)
    assert saved.status_code == 201
    assert len(client.get("/api/v1/saved-jobs", headers=u_headers).json()["items"]) == 1

    # Delete account data deletes stored file & rows
    resume_row = db_session.get(Resume, up1["resume_id"])
    assert resume_row is not None
    file_key = resume_row.source_file_key
    storage = get_storage(test_settings)
    assert file_key and storage.exists(file_key)

    deleted = client.delete("/api/v1/account/data", headers=u_headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["deleted_files"] >= 1
    assert not storage.exists(file_key)
    assert client.get("/api/v1/auth/me", headers=u_headers).status_code == 401
