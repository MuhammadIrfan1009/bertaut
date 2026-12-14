"""Add blueprint 7.1 full-text index on jobs and owner resume index

Revision ID: 0003_blueprint_71_indexes
Revises: 0002_p1_schema
Create Date: 2026-12-14 00:00:00.000000

"""
from __future__ import annotations

from alembic import op

revision = "0003_blueprint_71_indexes"
down_revision = "0002_p1_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_resumes_owner_created",
        "resumes",
        ["owner_user_id", "created_at"],
        unique=False,
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX ix_jobs_fts ON jobs USING gin ("
            "to_tsvector('simple', coalesce(title, '') || ' ' || "
            "coalesce(company_name, '') || ' ' || coalesce(description_text, ''))"
            ")"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_jobs_fts")
    op.drop_index("ix_resumes_owner_created", table_name="resumes")
