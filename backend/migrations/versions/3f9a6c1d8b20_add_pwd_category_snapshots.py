"""add pwd_category_snapshots: the last complete read of each PWD Work Report category

Revision ID: 3f9a6c1d8b20
Revises: 8c1f0b7d2e64
Create Date: 2026-12-08

Only adds a table; nothing that exists is changed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "3f9a6c1d8b20"
down_revision: str | Sequence[str] | None = "8c1f0b7d2e64"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pwd_category_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("projects", postgresql.JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("category_id", name="uq_pwd_category_snapshots_category_id"),
    )


def downgrade() -> None:
    op.drop_table("pwd_category_snapshots")
