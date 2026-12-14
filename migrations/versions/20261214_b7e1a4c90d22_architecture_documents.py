"""architecture documents: one row per version of the architecture agent's plan

Revision ID: b7e1a4c90d22
Revises: 4783db46d9d4
Create Date: 2026-12-14 15:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "b7e1a4c90d22"
down_revision: Union[str, Sequence[str], None] = "4783db46d9d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "architecture_documents",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("research_report_id", sa.UUID(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["research_report_id"], ["research_reports.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "version", name="uq_architecture_documents_project_id_version"),
    )
    op.create_index(op.f("ix_architecture_documents_project_id"), "architecture_documents", ["project_id"], unique=False)
    op.create_index(
        op.f("ix_architecture_documents_research_report_id"),
        "architecture_documents",
        ["research_report_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_architecture_documents_research_report_id"), table_name="architecture_documents")
    op.drop_index(op.f("ix_architecture_documents_project_id"), table_name="architecture_documents")
    op.drop_table("architecture_documents")
