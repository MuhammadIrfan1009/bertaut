from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.modules.cv.models import CVDocument
from app.modules.matching.models import Analysis
from app.modules.resume.models import GuestSession, Resume, ResumeVersion


def test_single_owner_check_constraints_enforced(db_session: Session) -> None:
    guest = GuestSession(
        token_hash="hash-check-test",
        expires_at=utc_now(),
        consent_state={"accepted": True},
    )
    db_session.add(guest)
    db_session.commit()

    # 1. Resume with neither owner fails CHECK constraint
    db_session.add(Resume(title="No owner", parse_status="manual"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # 2. Resume with both owners fails CHECK constraint
    db_session.add(
        Resume(
            owner_user_id="00000000-0000-0000-0000-000000000001",
            guest_session_id=guest.id,
            title="Both owners",
            parse_status="manual",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # 3. CVDocument with neither owner fails CHECK constraint
    db_session.add(CVDocument(title="No owner CV", content={}, version_no=1, status="draft"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # 4. Analysis with neither owner fails CHECK constraint
    valid_res = Resume(guest_session_id=guest.id, title="Valid", parse_status="manual")
    db_session.add(valid_res)
    db_session.flush()
    ver = ResumeVersion(
        resume_id=valid_res.id,
        version_no=1,
        source_type="manual",
        structured_content={},
        plain_text="",
    )
    db_session.add(ver)
    db_session.flush()
    db_session.add(
        Analysis(
            resume_version_id=ver.id,
            job_snapshot={},
            locale="id-ID",
            score_version="v1",
            status="queued",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_blueprint_71_indexes_present(db_session: Session) -> None:
    inspector = inspect(db_session.bind)
    expected_indexes = {
        "jobs": {"ix_jobs_search_filters", "ix_jobs_canonical_url"},
        "analyses": {"ix_analyses_owner_created", "ix_analyses_guest_created"},
        "resume_skills": {"ix_resume_skills_version_skill"},
        "job_requirements": {"ix_job_requirements_job_skill"},
    }
    for table, required in expected_indexes.items():
        actual = {idx["name"] for idx in inspector.get_indexes(table)}
        assert required.issubset(actual), f"Missing indexes on {table}: {required - actual}"


def test_malformed_uuid_returns_404_not_500(client: TestClient) -> None:
    guest = client.post("/api/v1/guest-sessions", json={"consent_accepted": True}).json()
    headers = {"Authorization": f"Bearer {guest['session_token']}"}

    assert client.get("/api/v1/jobs/not-a-uuid").status_code == 404
    assert client.get("/api/v1/resumes/not-a-uuid", headers=headers).status_code == 404
    assert client.get("/api/v1/analyses/not-a-uuid", headers=headers).status_code == 404
    assert client.get("/api/v1/cv-documents/not-a-uuid", headers=headers).status_code == 404
    assert client.get("/api/v1/tasks/not-a-uuid", headers=headers).status_code == 404
