"""add web_search_cache: official-site leads found by a web search, kept for a few days

Revision ID: b7e2d4a91c35
Revises: 3f9a6c1d8b20
Create Date: 2026-12-08

Only adds a table; nothing that exists is changed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b7e2d4a91c35"
down_revision: str | Sequence[str] | None = "3f9a6c1d8b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "web_search_cache",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("query_key", sa.String(length=64), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("searched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("leads", postgresql.JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("query_key", name="uq_web_search_cache_query_key"),
    )


def downgrade() -> None:
    op.drop_table("web_search_cache")
