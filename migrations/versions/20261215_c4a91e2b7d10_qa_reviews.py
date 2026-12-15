"""qa reviews: one row per version of the QA agent's report

Revision ID: c4a91e2b7d10
Revises: 07ee3a84a405
Create Date: 2026-12-15 16:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c4a91e2b7d10"
down_revision: Union[str, Sequence[str], None] = "07ee3a84a405"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "qa_reviews",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("code_build_id", sa.UUID(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["code_build_id"], ["code_builds.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "version", name="uq_qa_reviews_project_id_version"),
    )
    op.create_index(op.f("ix_qa_reviews_code_build_id"), "qa_reviews", ["code_build_id"], unique=False)
    op.create_index(op.f("ix_qa_reviews_project_id"), "qa_reviews", ["project_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_qa_reviews_project_id"), table_name="qa_reviews")
    op.drop_index(op.f("ix_qa_reviews_code_build_id"), table_name="qa_reviews")
    op.drop_table("qa_reviews")
