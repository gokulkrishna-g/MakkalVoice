"""Initial PostGIS schema for MakkalVoice.

Revision ID: 0001_initial_postgis
Revises:
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
import geoalchemy2

revision: str = "0001_initial_postgis"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "local_bodies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("name_ta", sa.String(180), nullable=False),
        sa.Column("town_lgd_code", sa.Integer(), nullable=True),
        sa.Column("census_code", sa.String(32), nullable=True),
        sa.Column("state_name", sa.String(80), nullable=False),
        sa.Column("source_dataset", sa.String(200), nullable=False),
        sa.Column("boundary", geoalchemy2.Geometry(geometry_type="MULTIPOLYGON", srid=4326), nullable=True),
    )
    op.create_index("ix_local_bodies_code", "local_bodies", ["code"], unique=True)

    op.create_table(
        "wards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("local_body_id", sa.Integer(), sa.ForeignKey("local_bodies.id"), nullable=False),
        sa.Column("ward_number", sa.Integer(), nullable=False, unique=True),
        sa.Column("ward_name", sa.String(120), nullable=False),
        sa.Column("ward_name_ta", sa.String(120), nullable=False),
        sa.Column("ward_lgd_code", sa.Integer(), nullable=True, unique=True),
        sa.Column("zone_name", sa.String(80), nullable=False),
        sa.Column("zone_name_ta", sa.String(80), nullable=False),
        sa.Column("area_sq_km", sa.Float(), nullable=False),
        sa.Column("centroid_lat", sa.Float(), nullable=False),
        sa.Column("centroid_lon", sa.Float(), nullable=False),
        sa.Column("source_dataset", sa.String(200), nullable=False),
        sa.Column("boundary", geoalchemy2.Geometry(geometry_type="MULTIPOLYGON", srid=4326), nullable=False),
    )
    op.create_index("ix_wards_ward_number", "wards", ["ward_number"], unique=True)
    op.create_index("ix_wards_zone_name", "wards", ["zone_name"])
    op.execute("CREATE INDEX IF NOT EXISTS idx_wards_boundary_gist ON wards USING GIST (boundary)")

    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(48), nullable=False, unique=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("name_ta", sa.String(180), nullable=False),
        sa.Column("parent_agency", sa.String(180), nullable=False),
        sa.Column("jurisdiction_scope", sa.String(80), nullable=False),
        sa.Column("sla_hours", sa.Integer(), nullable=False),
        sa.Column("is_external_state", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source_reference", sa.String(255), nullable=False),
    )
    op.create_index("ix_departments_code", "departments", ["code"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("phone", sa.String(20), nullable=True, unique=True),
        sa.Column("email", sa.String(160), nullable=True, unique=True),
        sa.Column("worker_code", sa.String(40), nullable=True, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("preferred_lang", sa.String(8), nullable=False, server_default="ta"),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("departments.id"), nullable=True),
        sa.Column("ward_id", sa.Integer(), sa.ForeignKey("wards.id"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("otp_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_role", "users", ["role"])
    op.create_index("ix_users_phone", "users", ["phone"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_worker_code", "users", ["worker_code"], unique=True)

    op.create_table(
        "otp_challenges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("identifier", sa.String(160), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("otp_code_hash", sa.String(255), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_otp_challenges_identifier", "otp_challenges", ["identifier"])

    op.create_table(
        "infrastructure_assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_code", sa.String(64), nullable=False, unique=True),
        sa.Column("osm_id", sa.BigInteger(), nullable=True),
        sa.Column("osm_type", sa.String(24), nullable=True),
        sa.Column("asset_type", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("highway_class", sa.String(48), nullable=True),
        sa.Column("ward_id", sa.Integer(), sa.ForeignKey("wards.id"), nullable=True),
        sa.Column("owning_department_id", sa.Integer(), sa.ForeignKey("departments.id"), nullable=True),
        sa.Column("candidate_department_name", sa.String(180), nullable=False),
        sa.Column("ownership_verification_status", sa.String(48), nullable=False),
        sa.Column("ownership_confidence", sa.Float(), nullable=False),
        sa.Column("length_m", sa.Float(), nullable=True),
        sa.Column("centroid_lat", sa.Float(), nullable=False),
        sa.Column("centroid_lon", sa.Float(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("source_dataset", sa.String(200), nullable=False),
        sa.Column("geom", geoalchemy2.Geometry(geometry_type="GEOMETRY", srid=4326), nullable=False),
    )
    op.create_index("ix_infra_asset_type", "infrastructure_assets", ["asset_type"])
    op.create_index("ix_infra_ward_id", "infrastructure_assets", ["ward_id"])
    op.execute("CREATE INDEX IF NOT EXISTS idx_infra_geom_gist ON infrastructure_assets USING GIST (geom)")

    op.create_table(
        "asset_relationships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_asset_id", sa.Integer(), sa.ForeignKey("infrastructure_assets.id"), nullable=False),
        sa.Column("target_asset_id", sa.Integer(), sa.ForeignKey("infrastructure_assets.id"), nullable=False),
        sa.Column("relationship_type", sa.String(48), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("evidence_note", sa.String(255), nullable=False),
    )
    op.create_index("ix_asset_rel_src", "asset_relationships", ["source_asset_id"])
    op.create_index("ix_asset_rel_tgt", "asset_relationships", ["target_asset_id"])

    op.create_table(
        "complaint_clusters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cluster_code", sa.String(48), nullable=False, unique=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("title_ta", sa.String(200), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("ward_id", sa.Integer(), sa.ForeignKey("wards.id"), nullable=True),
        sa.Column("centroid_lat", sa.Float(), nullable=False),
        sa.Column("centroid_lon", sa.Float(), nullable=False),
        sa.Column("centroid_geom", geoalchemy2.Geometry(geometry_type="POINT", srid=4326), nullable=True),
        sa.Column("complaint_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("probable_cause", sa.Text(), nullable=False),
        sa.Column("cause_confidence", sa.Float(), nullable=False),
        sa.Column("algorithm", sa.String(64), nullable=False),
        sa.Column("estimated_cost_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost_source_type", sa.String(64), nullable=False),
        sa.Column("impact_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("impact_per_rupee", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(32), nullable=False, server_default="OPEN"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "complaints",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_number", sa.String(40), nullable=False, unique=True),
        sa.Column("citizen_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("ward_id", sa.Integer(), sa.ForeignKey("wards.id"), nullable=True),
        sa.Column("cluster_id", sa.Integer(), sa.ForeignKey("complaint_clusters.id"), nullable=True),
        sa.Column("primary_department_id", sa.Integer(), sa.ForeignKey("departments.id"), nullable=True),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("language", sa.String(8), nullable=False, server_default="ta"),
        sa.Column("severity", sa.String(24), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("location", geoalchemy2.Geography(geometry_type="POINT", srid=4326), nullable=False),
        sa.Column("address_text", sa.String(255), nullable=False),
        sa.Column("privacy_location_blurred", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consent_given", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("media_urls_json", sa.JSON(), nullable=False),
        sa.Column("voice_note_url", sa.String(255), nullable=True),
        sa.Column("image_phash", sa.String(64), nullable=True),
        sa.Column("exif_lat", sa.Float(), nullable=True),
        sa.Column("exif_lon", sa.Float(), nullable=True),
        sa.Column("exif_timestamp", sa.String(64), nullable=True),
        sa.Column("verification_status", sa.String(24), nullable=False),
        sa.Column("verification_notes", sa.Text(), nullable=False),
        sa.Column("is_flagged_suspicious", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ping_pong_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_ping_pong_flagged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("data_origin", sa.String(48), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_complaints_status", "complaints", ["status"])
    op.create_index("ix_complaints_ward", "complaints", ["ward_id"])
    op.create_index("ix_complaints_cat", "complaints", ["category"])
    op.create_index("ix_complaints_phash", "complaints", ["image_phash"])
    op.execute("CREATE INDEX IF NOT EXISTS idx_complaints_location_gist ON complaints USING GIST (location)")

    op.create_table(
        "complaint_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("complaint_id", sa.Integer(), sa.ForeignKey("complaints.id"), nullable=False),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("assigned_worker_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("role_type", sa.String(24), nullable=False),
        sa.Column("subtask_title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_assignments_complaint", "complaint_assignments", ["complaint_id"])
    op.create_index("ix_assignments_worker", "complaint_assignments", ["assigned_worker_id"])

    op.create_table(
        "complaint_transfers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("complaint_id", sa.Integer(), sa.ForeignKey("complaints.id"), nullable=False),
        sa.Column("assignment_id", sa.Integer(), sa.ForeignKey("complaint_assignments.id"), nullable=True),
        sa.Column("from_department_id", sa.Integer(), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("to_department_id", sa.Integer(), sa.ForeignKey("departments.id"), nullable=True),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action_type", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("transfer_index", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_transfers_complaint", "complaint_transfers", ["complaint_id"])

    op.create_table(
        "ownership_disputes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("complaint_id", sa.Integer(), sa.ForeignKey("complaints.id"), nullable=False),
        sa.Column("raised_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("candidate_departments_json", sa.JSON(), nullable=False),
        sa.Column("ai_recommended_dept_id", sa.Integer(), sa.ForeignKey("departments.id"), nullable=True),
        sa.Column("ai_confidence", sa.Float(), nullable=False),
        sa.Column("ai_reasoning", sa.Text(), nullable=False),
        sa.Column("nearby_assets_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("resolved_by_admin_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("final_department_id", sa.Integer(), sa.ForeignKey("departments.id"), nullable=True),
        sa.Column("admin_decision_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "repair_proofs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("complaint_id", sa.Integer(), sa.ForeignKey("complaints.id"), nullable=False),
        sa.Column("assignment_id", sa.Integer(), sa.ForeignKey("complaint_assignments.id"), nullable=True),
        sa.Column("worker_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("before_image_url", sa.String(255), nullable=True),
        sa.Column("after_image_url", sa.String(255), nullable=False),
        sa.Column("after_phash", sa.String(64), nullable=True),
        sa.Column("ssim_similarity", sa.Float(), nullable=True),
        sa.Column("histogram_diff", sa.Float(), nullable=True),
        sa.Column("exif_lat", sa.Float(), nullable=True),
        sa.Column("exif_lon", sa.Float(), nullable=True),
        sa.Column("exif_timestamp", sa.String(64), nullable=True),
        sa.Column("distance_from_complaint_m", sa.Float(), nullable=True),
        sa.Column("verification_result", sa.String(24), nullable=False),
        sa.Column("verification_reason", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("privacy_blurred", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "citizen_confirmations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("complaint_id", sa.Integer(), sa.ForeignKey("complaints.id"), nullable=False),
        sa.Column("citizen_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=False),
        sa.Column("dispute_image_url", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "cost_tables",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("work_code", sa.String(64), nullable=False, unique=True),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("unit", sa.String(48), nullable=False),
        sa.Column("base_unit_cost_inr", sa.Float(), nullable=False),
        sa.Column("coimbatore_uplift_pct", sa.Float(), nullable=False),
        sa.Column("gst_overheads_pct", sa.Float(), nullable=False),
        sa.Column("effective_unit_cost_inr", sa.Float(), nullable=False),
        sa.Column("typical_cluster_units", sa.Float(), nullable=False),
        sa.Column("cost_source_type", sa.String(64), nullable=False),
        sa.Column("source_reference", sa.String(255), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "rainfall_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("observed_date", sa.Date(), nullable=False, unique=True),
        sa.Column("precipitation_mm", sa.Float(), nullable=False),
        sa.Column("rain_mm", sa.Float(), nullable=False),
        sa.Column("precipitation_hours", sa.Float(), nullable=False),
        sa.Column("temp_max_c", sa.Float(), nullable=True),
        sa.Column("temp_min_c", sa.Float(), nullable=True),
        sa.Column("monsoon_season", sa.String(24), nullable=False),
        sa.Column("rolling_7d_rain_mm", sa.Float(), nullable=False),
        sa.Column("heavy_rain_flag", sa.Boolean(), nullable=False),
        sa.Column("source_dataset", sa.String(200), nullable=False),
    )
    op.create_index("ix_rainfall_observed_date", "rainfall_records", ["observed_date"], unique=True)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("actor_role", sa.String(32), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(48), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("complaint_id", sa.Integer(), sa.ForeignKey("complaints.id"), nullable=True),
        sa.Column("notification_type", sa.String(40), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("title_ta", sa.String(180), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("message_ta", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])


def downgrade() -> None:
    for tbl in [
        "notifications", "audit_logs", "rainfall_records", "cost_tables",
        "citizen_confirmations", "repair_proofs", "ownership_disputes",
        "complaint_transfers", "complaint_assignments", "complaints",
        "complaint_clusters", "asset_relationships", "infrastructure_assets",
        "otp_challenges", "users", "departments", "wards", "local_bodies",
    ]:
        op.drop_table(tbl)
