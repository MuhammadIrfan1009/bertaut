from __future__ import annotations

from datetime import timedelta

import fitz
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import hash_token
from app.db.base import utc_now
from app.modules.resume.models import GuestSession, ResumeVersion
from app.modules.resume.parser import _extract_column_aware_page_text


def _make_pdf_bytes(pages: list[str], encrypt_password: str | None = None) -> bytes:
    doc = fitz.open()
    for content in pages:
        page = doc.new_page()
        if content:
            page.insert_text((72, 72), content)
    if encrypt_password:
        data = doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=encrypt_password,
            user_pw=encrypt_password,
        )
    else:
        data = doc.tobytes()
    doc.close()
    return data


def _create_guest(client: TestClient) -> dict:
    resp = client.post("/api/v1/guest-sessions", json={"consent_accepted": True})
    assert resp.status_code == 201
    return resp.json()


def test_guest_session_auth_and_expiry(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    # Missing auth
    resp = client.get("/api/v1/resumes/00000000-0000-0000-0000-000000000001")
    assert resp.status_code == 401
    assert resp.json()["code"] == "GUEST_AUTH_REQUIRED"

    # Invalid token
    resp = client.get(
        "/api/v1/resumes/00000000-0000-0000-0000-000000000001",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "INVALID_GUEST_SESSION"

    # Expired token
    guest = _create_guest(client)
    token_hash = hash_token(guest["session_token"], test_settings.secret_key)
    row = db_session.query(GuestSession).filter(GuestSession.token_hash == token_hash).one()
    row.expires_at = utc_now() - timedelta(minutes=5)
    db_session.commit()

    resp = client.get(
        "/api/v1/resumes/00000000-0000-0000-0000-000000000001",
        headers={"Authorization": f"Bearer {guest['session_token']}"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "GUEST_SESSION_EXPIRED"


def test_pdf_upload_validation_rejects_bad_files(
    client: TestClient, test_settings: Settings
) -> None:
    guest = _create_guest(client)
    headers = {"Authorization": f"Bearer {guest['session_token']}"}

    # 1. Wrong MIME / magic bytes
    resp = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("evil.pdf", b"#!/bin/sh\nrm -rf /", "application/pdf")},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_PDF"

    # 2. Corrupt PDF with %PDF- header
    resp = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("corrupt.pdf", b"%PDF-1.7 corrupt bytes here", "application/pdf")},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "INVALID_PDF"

    # 3. Encrypted PDF
    encrypted = _make_pdf_bytes(["Secret Resume"], encrypt_password="secret")
    resp = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("locked.pdf", encrypted, "application/pdf")},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "ENCRYPTED_PDF"

    # 4. Too many pages
    many_pages = _make_pdf_bytes(["Page text"] * (test_settings.max_pdf_pages + 2))
    resp = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("long.pdf", many_pages, "application/pdf")},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "TOO_MANY_PAGES"

    # 5. Oversized payload
    big_bytes = b"%PDF-1.7 " + (b"0" * (test_settings.max_upload_size_bytes + 10))
    resp = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("huge.pdf", big_bytes, "application/pdf")},
    )
    assert resp.status_code == 413
    assert resp.json()["code"] == "FILE_TOO_LARGE"


def test_cross_session_access_is_forbidden(client: TestClient) -> None:
    guest_a = _create_guest(client)
    guest_b = _create_guest(client)

    pdf = _make_pdf_bytes(["Budi Santoso\nSummary\nBackend Engineer Python FastAPI"])
    upload = client.post(
        "/api/v1/resumes/upload",
        headers={"Authorization": f"Bearer {guest_a['session_token']}"},
        files={"file": ("budi.pdf", pdf, "application/pdf")},
    )
    assert upload.status_code == 201
    resume_id = upload.json()["resume_id"]

    # Guest B cannot read Guest A's resume
    forbidden = client.get(
        f"/api/v1/resumes/{resume_id}",
        headers={"Authorization": f"Bearer {guest_b['session_token']}"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "FORBIDDEN"


def test_parse_review_and_immutable_correction(
    client: TestClient, db_session: Session
) -> None:
    guest = _create_guest(client)
    headers = {"Authorization": f"Bearer {guest['session_token']}"}

    cv_text = (
        "Budi Santoso\n"
        "Backend Engineer\n\n"
        "Summary\n"
        "Backend engineer with 2 years building REST API using Python, FastAPI, and PostgreSQL.\n\n"
        "Experience\n"
        "Backend Engineer - PT Karya Digital\n"
        "Jan 2024 - Present\n"
        "- Built REST API endpoints with FastAPI and PostgreSQL\n"
        "- Containerized services using Docker\n\n"
        "Education\n"
        "Universitas Indonesia\n"
        "S1 Ilmu Komputer\n"
        "2019 - 2023\n\n"
        "Skills\n"
        "Python, FastAPI, PostgreSQL, Docker, Git\n"
    )
    pdf = _make_pdf_bytes([cv_text])

    upload = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("cv_budi.pdf", pdf, "application/pdf")},
    )
    assert upload.status_code == 201
    resume_id = upload.json()["resume_id"]

    parse_resp = client.post(f"/api/v1/resumes/{resume_id}/parse", headers=headers)
    assert parse_resp.status_code == 202
    task_id = parse_resp.json()["task_id"]

    task_resp = client.get(f"/api/v1/tasks/{task_id}", headers=headers)
    assert task_resp.status_code == 200
    task_data = task_resp.json()
    assert task_data["status"] == "completed"
    version_id = task_data["result_ref"]["version_id"]

    resume_detail = client.get(f"/api/v1/resumes/{resume_id}", headers=headers)
    assert resume_detail.status_code == 200
    detail = resume_detail.json()
    assert detail["parse_status"] == "parsed"
    assert detail["active_version"]["version_no"] == 1
    skill_names = {s["name"] for s in detail["active_version"]["structured_content"]["skills"]}
    assert {"Python", "FastAPI", "PostgreSQL", "Docker"}.issubset(skill_names)

    # Correct structured resume -> creates new immutable version_no=2
    updated_content = detail["active_version"]["structured_content"]
    updated_content["summary"] = "Updated backend engineer summary with Redis experience."
    updated_content["skills"].append({"name": "Redis", "confidence": 1.0})

    put_resp = client.put(
        f"/api/v1/resume-versions/{version_id}",
        headers=headers,
        json={"title": "CV Budi Updated", "structured_content": updated_content},
    )
    assert put_resp.status_code == 200
    v2 = put_resp.json()
    assert v2["version_no"] == 2
    assert v2["source_type"] == "editor"

    # Verify version 1 remained immutable in DB
    v1_row = db_session.get(ResumeVersion, version_id)
    assert v1_row is not None
    assert v1_row.version_no == 1
    assert "Redis experience" not in v1_row.structured_content["summary"]


def test_scanned_pdf_and_manual_fallback(client: TestClient) -> None:
    guest = _create_guest(client)
    headers = {"Authorization": f"Bearer {guest['session_token']}"}

    # Empty/image-like PDF with no text layer
    scanned_pdf = _make_pdf_bytes([""])
    upload = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("scan.pdf", scanned_pdf, "application/pdf")},
    )
    assert upload.status_code == 201
    resume_id = upload.json()["resume_id"]

    parse_resp = client.post(f"/api/v1/resumes/{resume_id}/parse", headers=headers)
    assert parse_resp.status_code == 202
    task_id = parse_resp.json()["task_id"]

    task_resp = client.get(f"/api/v1/tasks/{task_id}", headers=headers)
    assert task_resp.status_code == 200
    assert task_resp.json()["status"] == "failed"
    assert task_resp.json()["error"]["code"] == "SCANNED_PDF_UNSUPPORTED"

    # Manual fallback succeeds
    manual_resp = client.post(
        "/api/v1/resumes/manual",
        headers=headers,
        json={
            "title": "CV Manual Budi",
            "structured_content": {
                "headline": "Backend Developer",
                "summary": "Pengembang Python & FastAPI.",
                "skills": [{"name": "Python"}, {"name": "FastAPI"}],
                "experiences": [],
                "educations": [],
            },
        },
    )
    assert manual_resp.status_code == 201
    assert manual_resp.json()["parse_status"] == "manual"
    assert manual_resp.json()["active_version"]["version_no"] == 1


def test_two_column_pdf_and_letter_spaced_headers(client: TestClient) -> None:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    # Top full-width section
    page.insert_text((30, 50), "NAMA KANDIDAT")
    page.insert_text((30, 80), "P R O F I L")
    page.insert_text((30, 100), "Mahasiswa Sistem Informasi yang berfokus pada pengembangan web Laravel dan React.")
    # Two-column section below y=160
    page.insert_text((30, 180), "P E N D I D I K A N")
    page.insert_text((30, 200), "Universitas Nusantara")
    page.insert_text((30, 215), "S1 Sistem Informasi 2023 - Sekarang")
    page.insert_text((30, 260), "S K I L L T E K N I S")
    page.insert_text((30, 280), "Python, TypeScript, React, PHP")
    page.insert_text((30, 300), "PostgreSQL, Git")

    page.insert_text((260, 180), "P E N G A L A M A N K E R JA")
    page.insert_text((260, 200), "PT Digital Nusantara")
    page.insert_text((260, 215), "Magang Web Developer Nov 2025 - Mar 2026")
    page.insert_text((260, 235), "- Membangun aplikasi internal Laravel dan React")
    page.insert_text((260, 260), "S O F T S K I L L S")
    page.insert_text((260, 280), "Team Collaboration, Problem Solving")
    pdf_bytes = doc.tobytes()
    doc.close()

    guest = _create_guest(client)
    headers = {"Authorization": f"Bearer {guest['session_token']}"}
    up = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("two_col.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201
    resume_id = up.json()["resume_id"]

    parse = client.post(f"/api/v1/resumes/{resume_id}/parse", headers=headers)
    assert parse.status_code == 202

    detail = client.get(f"/api/v1/resumes/{resume_id}", headers=headers).json()
    sc = detail["active_version"]["structured_content"]
    assert "Laravel" in (sc["summary"] or "")
    assert len(sc["educations"]) >= 1
    assert len(sc["experiences"]) >= 1
    skill_names = {s["name"] for s in sc["skills"]}
    assert {"Python", "TypeScript", "React", "PHP"}.issubset(skill_names)
    assert detail["active_version"]["plain_text"]


def test_two_column_and_single_column_pdf_layout_matrix() -> None:
    """Verify 2-column vs 1-column layout detection across 6 distinct synthetic layouts."""

    def render_and_extract_lines(draw_fn) -> list[str]:
        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        draw_fn(page)
        pdf_bytes = doc.tobytes()
        doc.close()
        parsed_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        text = _extract_column_aware_page_text(parsed_doc[0])
        parsed_doc.close()
        return text.splitlines()

    def draw_2col_short(p) -> None:
        p.insert_text((30, 50), "SINTETIS DUA KOLOM")
        p.insert_text((30, 80), "P R O F I L")
        p.insert_text((30, 100), "Pengembang web dengan pengalaman PHP Laravel dan MySQL.")
        p.insert_text((30, 180), "P E N D I D I K A N")
        p.insert_text((30, 200), "Universitas Sriwijaya")
        p.insert_text((30, 216), "S1 Sistem Informasi 2022 - 2026")
        p.insert_text((30, 260), "S K I L L T E K N I S")
        p.insert_text((30, 280), "PHP, Laravel, TypeScript")
        p.insert_text((30, 296), "MySQL, React, Git")
        p.insert_text((260, 180), "P E N G A L A M A N K E R JA")
        p.insert_text((260, 200), "PT Karya Web - Magang Backend")
        p.insert_text((260, 216), "Jan 2025 - Jun 2025")
        p.insert_text((260, 232), "- Membangun aplikasi internal menggunakan PHP Laravel")

    def draw_2col_sidebar(p) -> None:
        p.insert_text((30, 50), "SITI RAHMA")
        p.insert_text((30, 70), "Data Analyst")
        p.insert_text((30, 120), "SKILLS")
        for i, item in enumerate(["SQL", "Python", "Pandas", "Power BI", "Excel"]):
            p.insert_text((30, 140 + i * 16), item)
        p.insert_text((210, 120), "EXPERIENCE")
        p.insert_text((210, 140), "Data Analyst - PT Retail Jaya")
        p.insert_text((210, 156), "2022 - Present")
        p.insert_text((210, 172), "- Built dashboards using Power BI and SQL")

    def draw_2col_5050(p) -> None:
        p.insert_text((30, 50), "ANDI PRATAMA")
        p.insert_text((30, 90), "SUMMARY")
        p.insert_text((30, 108), "Backend developer with Python FastAPI and PostgreSQL experience.")
        p.insert_text((30, 150), "EXPERIENCE")
        p.insert_text((30, 168), "PT Satu - Backend")
        p.insert_text((30, 184), "2023 - Present")
        p.insert_text((30, 200), "- FastAPI APIs")
        p.insert_text((310, 150), "EDUCATION")
        p.insert_text((310, 168), "Institut Teknologi Bandung")
        p.insert_text((310, 184), "S1 Informatika 2018 - 2022")
        p.insert_text((310, 216), "SKILLS")
        p.insert_text((310, 232), "Python, FastAPI, Docker")

    def draw_1col_right_dates(p) -> None:
        p.insert_text((40, 50), "BUDI SANTOSO")
        p.insert_text((40, 80), "EXPERIENCE")
        p.insert_text((40, 100), "Backend Engineer - PT A")
        p.insert_text((450, 100), "2023 - Present")
        p.insert_text((40, 118), "- Built REST API using FastAPI and PostgreSQL")
        p.insert_text((40, 146), "Junior Developer - PT B")
        p.insert_text((450, 146), "2021 - 2023")
        p.insert_text((40, 164), "- Maintained Python microservices and CI/CD pipelines")
        p.insert_text((40, 194), "Universitas Indonesia - S1 Ilmu Komputer")
        p.insert_text((450, 194), "2017 - 2021")

    def draw_1col_skill_grid(p) -> None:
        p.insert_text((40, 50), "RINA KUSUMA")
        p.insert_text((40, 80), "EXPERIENCE")
        p.insert_text((40, 100), "Frontend Developer - PT Kreasi Digital (2022 - Present)")
        p.insert_text((40, 118), "- Built React and Next.js interfaces with TypeScript")
        p.insert_text((40, 150), "SKILLS")
        p.insert_text((40, 170), "React")
        p.insert_text((240, 170), "TypeScript")
        p.insert_text((400, 170), "Next.js")
        p.insert_text((40, 188), "Tailwind CSS")
        p.insert_text((240, 188), "Git")
        p.insert_text((400, 188), "REST API")

    def draw_1col_dense(p) -> None:
        p.insert_text((40, 50), "DEWI LESTARI")
        p.insert_text((40, 80), "SUMMARY")
        p.insert_text((40, 100), "Product manager with 4 years leading Agile Scrum teams.")
        p.insert_text((40, 130), "EXPERIENCE")
        p.insert_text((40, 150), "Product Manager - PT FinTech (2022 - Present)")
        p.insert_text((40, 168), "- Owned product roadmap, PRD, SQL analytics, and UI/UX experiments.")

    # 3 synthetic two-column PDFs must emit left column completely before right column
    l_short = render_and_extract_lines(draw_2col_short)
    assert l_short.index("S K I L L T E K N I S") < l_short.index("P E N G A L A M A N K E R JA")
    assert l_short.index("MySQL, React, Git") < l_short.index("PT Karya Web - Magang Backend")

    l_sidebar = render_and_extract_lines(draw_2col_sidebar)
    assert l_sidebar.index("Excel") < l_sidebar.index("EXPERIENCE")

    l_5050 = render_and_extract_lines(draw_2col_5050)
    assert l_5050.index("- FastAPI APIs") < l_5050.index("EDUCATION")

    # 3 synthetic single-column PDFs must preserve row-by-row order (no false 2-col split)
    l_dates = render_and_extract_lines(draw_1col_right_dates)
    assert any("Backend Engineer - PT A" in ln and "2023 - Present" in ln for ln in l_dates)

    l_grid = render_and_extract_lines(draw_1col_skill_grid)
    assert any("React" in ln and "TypeScript" in ln and "Next.js" in ln for ln in l_grid)

    l_dense = render_and_extract_lines(draw_1col_dense)
    assert any("Product manager with 4 years" in ln for ln in l_dense)
