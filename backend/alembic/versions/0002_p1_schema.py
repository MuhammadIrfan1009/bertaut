"""P1 schema for bertaut (B5 Job Discovery, B6 Accounts & Workspace, B7 CV Studio)

Revision ID: 0002_p1_schema
Revises: 0001_initial_p0
Create Date: 2026-12-12 01:00:00.000000

"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db.base import GUID, JSONType, UTCDateTime

revision = "0002_p1_schema"
down_revision = "0001_initial_p0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "job_providers",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("adapter_key", sa.String(length=64), nullable=False),
        sa.Column("terms_url", sa.String(length=512), nullable=True),
        sa.Column("api_base_url", sa.String(length=512), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("retention_policy", JSONType(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("adapter_key"),
    )

    op.create_table(
        "jobs",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("provider_id", GUID(), nullable=False),
        sa.Column("external_job_id", sa.String(length=255), nullable=False),
        sa.Column("canonical_url", sa.String(length=1024), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("work_mode", sa.String(length=64), nullable=True),
        sa.Column("employment_type", sa.String(length=64), nullable=True),
        sa.Column("salary_min", sa.Integer(), nullable=True),
        sa.Column("salary_max", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=True),
        sa.Column("description_text", sa.Text(), nullable=False),
        sa.Column("published_at", UTCDateTime(), nullable=True),
        sa.Column("fetched_at", UTCDateTime(), nullable=False),
        sa.Column("last_seen_at", UTCDateTime(), nullable=False),
        sa.Column("expires_at", UTCDateTime(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["job_providers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "external_job_id", name="uq_jobs_provider_external_id"),
    )
    op.create_index("ix_jobs_provider_id", "jobs", ["provider_id"], unique=False)
    op.create_index("ix_jobs_title", "jobs", ["title"], unique=False)
    op.create_index("ix_jobs_company_name", "jobs", ["company_name"], unique=False)
    op.create_index("ix_jobs_canonical_url", "jobs", ["canonical_url"], unique=False)
    op.create_index("ix_jobs_expires_at", "jobs", ["expires_at"], unique=False)
    op.create_index(
        "ix_jobs_search_filters",
        "jobs",
        ["location", "work_mode", "employment_type", "published_at"],
        unique=False,
    )

    op.create_table(
        "job_requirements",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("job_id", GUID(), nullable=False),
        sa.Column("requirement_type", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("normalized_skill_id", GUID(), nullable=True),
        sa.Column("importance", sa.String(length=32), nullable=False),
        sa.Column("evidence_span", JSONType(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id",], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["normalized_skill_id"], ["skills.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_job_requirements_job_skill",
        "job_requirements",
        ["job_id", "normalized_skill_id"],
        unique=False,
    )

    op.create_table(
        "users",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=True),
        sa.Column("auth_provider", sa.String(length=64), nullable=False),
        sa.Column("locale", sa.String(length=16), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.Column("deleted_at", UTCDateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "career_profiles",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("career_stage", sa.String(length=64), nullable=False),
        sa.Column("headline", sa.String(length=255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("target_roles", JSONType(), nullable=False),
        sa.Column("preferred_locations", JSONType(), nullable=False),
        sa.Column("work_modes", JSONType(), nullable=False),
        sa.Column("employment_types", JSONType(), nullable=False),
        sa.Column("salary_min", sa.Integer(), nullable=True),
        sa.Column("salary_max", sa.Integer(), nullable=True),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )

    op.create_table(
        "saved_jobs",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("job_id", GUID(), nullable=False),
        sa.Column("saved_at", UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "job_id", name="uq_saved_jobs_user_job"),
    )
    op.create_index("ix_saved_jobs_user_id", "saved_jobs", ["user_id"], unique=False)
    op.create_index("ix_saved_jobs_job_id", "saved_jobs", ["job_id"], unique=False)

    op.create_table(
        "applications",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("job_id", GUID(), nullable=True),
        sa.Column("external_url", sa.String(length=1024), nullable=True),
        sa.Column("company_snapshot", sa.String(length=255), nullable=False),
        sa.Column("role_snapshot", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("applied_at", UTCDateTime(), nullable=True),
        sa.Column("follow_up_at", UTCDateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_applications_user_id", "applications", ["user_id"], unique=False)
    op.create_index("ix_applications_user_status", "applications", ["user_id", "status"], unique=False)

    op.create_table(
        "cv_templates",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("layout_config", JSONType(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_cv_templates_slug", "cv_templates", ["slug"], unique=True)

    op.create_table(
        "cv_documents",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("owner_user_id", GUID(), nullable=True),
        sa.Column("guest_session_id", GUID(), nullable=True),
        sa.Column("source_resume_id", GUID(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("target_job_id", GUID(), nullable=True),
        sa.Column("template_id", GUID(), nullable=True),
        sa.Column("content", JSONType(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.CheckConstraint(
            "(owner_user_id IS NOT NULL AND guest_session_id IS NULL) OR "
            "(owner_user_id IS NULL AND guest_session_id IS NOT NULL)",
            name="ck_cv_documents_exactly_one_owner",
        ),
        sa.ForeignKeyConstraint(["guest_session_id"], ["guest_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_resume_id"], ["resumes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["template_id"], ["cv_templates.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cv_documents_owner_user_id", "cv_documents", ["owner_user_id"], unique=False)
    op.create_index(
        "ix_cv_documents_guest_session_id", "cv_documents", ["guest_session_id"], unique=False
    )


def downgrade() -> None:
    op.drop_table("cv_documents")
    op.drop_table("cv_templates")
    op.drop_table("applications")
    op.drop_table("saved_jobs")
    op.drop_table("career_profiles")
    op.drop_table("users")
    op.drop_table("job_requirements")
    op.drop_table("jobs")
    op.drop_table("job_providers")
