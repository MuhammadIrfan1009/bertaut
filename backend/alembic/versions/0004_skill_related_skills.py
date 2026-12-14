"""Add related_skills column to skills taxonomy table

Revision ID: 0004_skill_related_skills
Revises: 0003_blueprint_71_indexes
Create Date: 2026-12-14 00:00:00.000000

"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.db.base import StringListType

revision = "0004_skill_related_skills"
down_revision = "0003_blueprint_71_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    default_expr = (
        sa.text("'{}'::text[]")
        if bind.dialect.name == "postgresql"
        else sa.text("'[]'")
    )
    op.add_column(
        "skills",
        sa.Column(
            "related_skills",
            StringListType(),
            nullable=False,
            server_default=default_expr,
        ),
    )


def downgrade() -> None:
    op.drop_column("skills", "related_skills")
