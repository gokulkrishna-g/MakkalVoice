"""Add complaint_evidence table and semantic AI verification fields on repair_proofs.

Revision ID: 0002_evidence_semantic_ai
Revises: 0001_initial_postgis
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_evidence_semantic_ai"
down_revision: Union[str, None] = "0001_initial_postgis"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "complaint_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("complaint_id", sa.Integer(), sa.ForeignKey("complaints.id"), nullable=False),
        sa.Column("uploader_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("uploader_role", sa.String(24), nullable=False),
        sa.Column("evidence_role", sa.String(32), nullable=False),
        sa.Column("file_url", sa.String(300), nullable=False),
        sa.Column("original_filename", sa.String(200), nullable=False, server_default=""),
        sa.Column("mime_type", sa.String(80), nullable=False, server_default="image/jpeg"),
        sa.Column("phash", sa.String(64), nullable=True),
        sa.Column("exif_lat", sa.Float(), nullable=True),
        sa.Column("exif_lon", sa.Float(), nullable=True),
        sa.Column("exif_timestamp", sa.String(64), nullable=True),
        sa.Column("clip_category_match_score", sa.Float(), nullable=True),
        sa.Column("clip_top_label", sa.String(160), nullable=True),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_complaint_evidence_complaint_id", "complaint_evidence", ["complaint_id"])
    op.create_index("ix_complaint_evidence_role", "complaint_evidence", ["evidence_role"])

    op.add_column("repair_proofs", sa.Column("before_evidence_id", sa.Integer(), sa.ForeignKey("complaint_evidence.id"), nullable=True))
    op.add_column("repair_proofs", sa.Column("after_evidence_id", sa.Integer(), sa.ForeignKey("complaint_evidence.id"), nullable=True))
    op.add_column("repair_proofs", sa.Column("image_match_result", sa.String(40), nullable=False, server_default="UNCERTAIN"))
    op.add_column("repair_proofs", sa.Column("problem_resolution_result", sa.String(40), nullable=False, server_default="UNCERTAIN"))
    op.add_column("repair_proofs", sa.Column("before_category_score", sa.Float(), nullable=True))
    op.add_column("repair_proofs", sa.Column("after_resolved_score", sa.Float(), nullable=True))
    op.add_column("repair_proofs", sa.Column("scene_continuity_score", sa.Float(), nullable=True))
    op.alter_column("repair_proofs", "verification_result", type_=sa.String(32))
    op.alter_column("complaints", "verification_status", type_=sa.String(32))


def downgrade() -> None:
    op.drop_column("repair_proofs", "scene_continuity_score")
    op.drop_column("repair_proofs", "after_resolved_score")
    op.drop_column("repair_proofs", "before_category_score")
    op.drop_column("repair_proofs", "problem_resolution_result")
    op.drop_column("repair_proofs", "image_match_result")
    op.drop_column("repair_proofs", "after_evidence_id")
    op.drop_column("repair_proofs", "before_evidence_id")
    op.drop_table("complaint_evidence")
