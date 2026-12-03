"""Add citizen plagiarism strikes, focus priority score, and complaint priority weight.

Revision ID: 0003_plagiarism_focus_priority
Revises: 0002_evidence_semantic_ai
Create Date: 2026-12-04
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_plagiarism_focus_priority"
down_revision: Union[str, None] = "0002_evidence_semantic_ai"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("plagiarism_strikes", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("focus_priority_score", sa.Float(), nullable=False, server_default="1.0"))
    op.add_column("users", sa.Column("last_plagiarism_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("plagiarism_note", sa.Text(), nullable=True))

    op.add_column("complaints", sa.Column("is_marked_fake_plagiarism", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("complaints", sa.Column("priority_weight", sa.Float(), nullable=False, server_default="1.0"))
    op.create_index("ix_complaints_priority_weight", "complaints", ["priority_weight"])


def downgrade() -> None:
    op.drop_index("ix_complaints_priority_weight", table_name="complaints")
    op.drop_column("complaints", "priority_weight")
    op.drop_column("complaints", "is_marked_fake_plagiarism")
    op.drop_column("users", "plagiarism_note")
    op.drop_column("users", "last_plagiarism_at")
    op.drop_column("users", "focus_priority_score")
    op.drop_column("users", "plagiarism_strikes")
