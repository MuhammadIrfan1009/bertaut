"""Initial P0 schema for bertaut (B0-B4)

Revision ID: 0001_initial_p0
Revises:
Create Date: 2026-12-12 00:00:00.000000

"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db.base import GUID, JSONType, StringListType, UTCDateTime

revision = "0001_initial_p0"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guest_sessions",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", UTCDateTime(), nullable=False),
        sa.Column("consent_state", JSONType(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_guest_sessions_token_hash", "guest_sessions", ["token_hash"], unique=True)
    op.create_index("ix_guest_sessions_expires_at", "guest_sessions", ["expires_at"], unique=False)

    op.create_table(
        "skills",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("canonical_name", sa.String(length=128), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("aliases", StringListType(), nullable=False),
        sa.Column("taxonomy_version", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("canonical_name"),
    )
    op.create_index("ix_skills_category", "skills", ["category"], unique=False)

    op.create_table(
        "async_tasks",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("task_type", sa.String(length=64), nullable=False),
        sa.Column("owner_guest_session_id", GUID(), nullable=True),
        sa.Column("owner_user_id", GUID(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("result_ref", JSONType(), nullable=True),
        sa.Column("error_payload", JSONType(), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_async_tasks_owner_guest_session_id",
        "async_tasks",
        ["owner_guest_session_id"],
        unique=False,
    )
    op.create_index(
        "ix_async_tasks_owner_user_id", "async_tasks", ["owner_user_id"], unique=False
    )

    op.create_table(
        "resumes",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("owner_user_id", GUID(), nullable=True),
        sa.Column("guest_session_id", GUID(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("source_file_key", sa.String(length=512), nullable=True),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("parse_status", sa.String(length=32), nullable=False),
        sa.Column("active_version_id", GUID(), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("deleted_at", UTCDateTime(), nullable=True),
        sa.CheckConstraint(
            "(owner_user_id IS NOT NULL AND guest_session_id IS NULL) OR "
            "(owner_user_id IS NULL AND guest_session_id IS NOT NULL)",
            name="ck_resumes_exactly_one_owner",
        ),
        sa.ForeignKeyConstraint(["guest_session_id"], ["guest_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resumes_owner_user_id", "resumes", ["owner_user_id"], unique=False)
    op.create_index(
        "ix_resumes_guest_created", "resumes", ["guest_session_id", "created_at"], unique=False
    )

    op.create_table(
        "resume_versions",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("resume_id", GUID(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("structured_content", JSONType(), nullable=False),
        sa.Column("plain_text", sa.Text(), nullable=False),
        sa.Column("parser_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("created_by_user_id", GUID(), nullable=True),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resume_versions_resume_id", "resume_versions", ["resume_id"], unique=False)

    op.create_table(
        "experiences",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("resume_version_id", GUID(), nullable=False),
        sa.Column("role_title", sa.String(length=255), nullable=False),
        sa.Column("company", sa.String(length=255), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("start_date", sa.String(length=64), nullable=True),
        sa.Column("end_date", sa.String(length=64), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("achievements", JSONType(), nullable=False),
        sa.Column("evidence", JSONType(), nullable=False),
        sa.ForeignKeyConstraint(["resume_version_id"], ["resume_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_experiences_resume_version_id", "experiences", ["resume_version_id"], unique=False
    )

    op.create_table(
        "educations",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("resume_version_id", GUID(), nullable=False),
        sa.Column("institution", sa.String(length=255), nullable=False),
        sa.Column("degree", sa.String(length=255), nullable=True),
        sa.Column("field", sa.String(length=255), nullable=True),
        sa.Column("start_date", sa.String(length=64), nullable=True),
        sa.Column("end_date", sa.String(length=64), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["resume_version_id"], ["resume_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_educations_resume_version_id", "educations", ["resume_version_id"], unique=False
    )

    op.create_table(
        "resume_skills",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("resume_version_id", GUID(), nullable=False),
        sa.Column("skill_id", GUID(), nullable=True),
        sa.Column("raw_name", sa.String(length=128), nullable=False),
        sa.Column("proficiency", sa.String(length=64), nullable=True),
        sa.Column("evidence_text", sa.Text(), nullable=True),
        sa.Column("evidence_section", sa.String(length=64), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["resume_version_id"], ["resume_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_resume_skills_version_skill",
        "resume_skills",
        ["resume_version_id", "skill_id"],
        unique=False,
    )

    op.create_table(
        "analyses",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("owner_user_id", GUID(), nullable=True),
        sa.Column("guest_session_id", GUID(), nullable=True),
        sa.Column("resume_version_id", GUID(), nullable=False),
        sa.Column("job_id", GUID(), nullable=True),
        sa.Column("job_snapshot", JSONType(), nullable=False),
        sa.Column("input_jd_text", sa.Text(), nullable=True),
        sa.Column("locale", sa.String(length=16), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("score_numeric", sa.Integer(), nullable=True),
        sa.Column("confidence_numeric", sa.Float(), nullable=False),
        sa.Column("data_coverage", sa.Float(), nullable=False),
        sa.Column("insufficient_information", sa.Boolean(), nullable=False),
        sa.Column("insufficient_reason", sa.Text(), nullable=True),
        sa.Column("score_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("recommendations", JSONType(), nullable=False),
        sa.Column("keywords_analysis", JSONType(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("expires_at", UTCDateTime(), nullable=True),
        sa.CheckConstraint(
            "(owner_user_id IS NOT NULL AND guest_session_id IS NULL) OR "
            "(owner_user_id IS NULL AND guest_session_id IS NOT NULL)",
            name="ck_analyses_exactly_one_owner",
        ),
        sa.ForeignKeyConstraint(["guest_session_id"], ["guest_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["resume_version_id"], ["resume_versions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analyses_resume_version_id", "analyses", ["resume_version_id"], unique=False)
    op.create_index("ix_analyses_idempotency_key", "analyses", ["idempotency_key"], unique=False)
    op.create_index(
        "ix_analyses_owner_created", "analyses", ["owner_user_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_analyses_guest_created", "analyses", ["guest_session_id", "created_at"], unique=False
    )
    op.create_index("ix_analyses_expires_at", "analyses", ["expires_at"], unique=False)

    op.create_table(
        "analysis_dimensions",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("analysis_id", GUID(), nullable=False),
        sa.Column("dimension", sa.String(length=64), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("evidence", JSONType(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_analysis_dimensions_analysis_id",
        "analysis_dimensions",
        ["analysis_id"],
        unique=False,
    )

    op.create_table(
        "analysis_findings",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("analysis_id", GUID(), nullable=False),
        sa.Column("finding_type", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("evidence_text", sa.Text(), nullable=True),
        sa.Column("source_reference", JSONType(), nullable=True),
        sa.Column("recommendation", JSONType(), nullable=True),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_analysis_findings_analysis_id", "analysis_findings", ["analysis_id"], unique=False
    )

    op.create_table(
        "reports",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("analysis_id", GUID(), nullable=False),
        sa.Column("file_key", sa.String(length=512), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("generated_at", UTCDateTime(), nullable=False),
        sa.Column("expires_at", UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reports_analysis_id", "reports", ["analysis_id"], unique=False)
    op.create_index("ix_reports_expires_at", "reports", ["expires_at"], unique=False)


def downgrade() -> None:
    op.drop_table("reports")
    op.drop_table("analysis_findings")
    op.drop_table("analysis_dimensions")
    op.drop_table("analyses")
    op.drop_table("resume_skills")
    op.drop_table("educations")
    op.drop_table("experiences")
    op.drop_table("resume_versions")
    op.drop_table("resumes")
    op.drop_table("async_tasks")
    op.drop_table("skills")
    op.drop_table("guest_sessions")
