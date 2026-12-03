"""SQLAlchemy 2 + GeoAlchemy2 PostGIS models for MakkalVoice."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from geoalchemy2 import Geography, Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class LocalBody(Base):
    __tablename__ = "local_bodies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    name_ta: Mapped[str] = mapped_column(String(180))
    town_lgd_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    census_code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    state_name: Mapped[str] = mapped_column(String(80), default="Tamil Nadu")
    source_dataset: Mapped[str] = mapped_column(String(200), default="CCMC Ward KML")
    boundary: Mapped[Optional[object]] = mapped_column(Geometry("MULTIPOLYGON", srid=4326), nullable=True)

    wards: Mapped[list["Ward"]] = relationship(back_populates="local_body")


class Ward(Base):
    __tablename__ = "wards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    local_body_id: Mapped[int] = mapped_column(ForeignKey("local_bodies.id"), index=True)
    ward_number: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    ward_name: Mapped[str] = mapped_column(String(120))
    ward_name_ta: Mapped[str] = mapped_column(String(120))
    ward_lgd_code: Mapped[Optional[int]] = mapped_column(Integer, unique=True, nullable=True)
    zone_name: Mapped[str] = mapped_column(String(80), index=True)
    zone_name_ta: Mapped[str] = mapped_column(String(80))
    area_sq_km: Mapped[float] = mapped_column(Float, default=0.0)
    centroid_lat: Mapped[float] = mapped_column(Float)
    centroid_lon: Mapped[float] = mapped_column(Float)
    source_dataset: Mapped[str] = mapped_column(String(200))
    boundary: Mapped[object] = mapped_column(Geometry("MULTIPOLYGON", srid=4326))

    local_body: Mapped["LocalBody"] = relationship(back_populates="wards")

    __table_args__ = (
        Index("idx_wards_boundary_gist", "boundary", postgresql_using="gist"),
    )


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    name_ta: Mapped[str] = mapped_column(String(180))
    parent_agency: Mapped[str] = mapped_column(String(180))
    jurisdiction_scope: Mapped[str] = mapped_column(String(80), default="MUNICIPAL")
    sla_hours: Mapped[int] = mapped_column(Integer, default=72)
    is_external_state: Mapped[bool] = mapped_column(Boolean, default=False)
    source_reference: Mapped[str] = mapped_column(String(255))


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role: Mapped[str] = mapped_column(String(24), index=True)  # PUBLIC, WORKER, ADMIN_OFFICER
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[Optional[str]] = mapped_column(String(20), unique=True, index=True, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(160), unique=True, index=True, nullable=True)
    worker_code: Mapped[Optional[str]] = mapped_column(String(40), unique=True, index=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    preferred_lang: Mapped[str] = mapped_column(String(8), default="ta")
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    ward_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wards.id"), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    otp_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    plagiarism_strikes: Mapped[int] = mapped_column(Integer, default=0)
    focus_priority_score: Mapped[float] = mapped_column(Float, default=1.0)
    last_plagiarism_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    plagiarism_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OTPChallenge(Base):
    __tablename__ = "otp_challenges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    identifier: Mapped[str] = mapped_column(String(160), index=True)  # phone or email
    purpose: Mapped[str] = mapped_column(String(32), index=True)  # PUBLIC_LOGIN, ADMIN_2FA
    otp_code_hash: Mapped[str] = mapped_column(String(255))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InfrastructureAsset(Base):
    __tablename__ = "infrastructure_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    osm_id: Mapped[Optional[int]] = mapped_column(BigInteger, index=True, nullable=True)
    osm_type: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    asset_type: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(255))
    highway_class: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    ward_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wards.id"), nullable=True, index=True)
    owning_department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    candidate_department_name: Mapped[str] = mapped_column(String(180))
    ownership_verification_status: Mapped[str] = mapped_column(String(48), default="UNVERIFIED_RULE_INFERRED")
    ownership_confidence: Mapped[float] = mapped_column(Float, default=0.7)
    length_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    centroid_lat: Mapped[float] = mapped_column(Float)
    centroid_lon: Mapped[float] = mapped_column(Float)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    source_dataset: Mapped[str] = mapped_column(String(200))
    geom: Mapped[object] = mapped_column(Geometry("GEOMETRY", srid=4326))

    __table_args__ = (
        Index("idx_infra_geom_gist", "geom", postgresql_using="gist"),
    )


class AssetRelationship(Base):
    __tablename__ = "asset_relationships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_asset_id: Mapped[int] = mapped_column(ForeignKey("infrastructure_assets.id"), index=True)
    target_asset_id: Mapped[int] = mapped_column(ForeignKey("infrastructure_assets.id"), index=True)
    relationship_type: Mapped[str] = mapped_column(String(48), index=True)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    evidence_note: Mapped[str] = mapped_column(String(255))


class ComplaintCluster(Base):
    __tablename__ = "complaint_clusters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cluster_code: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    title_ta: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80), index=True)
    ward_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wards.id"), nullable=True, index=True)
    centroid_lat: Mapped[float] = mapped_column(Float)
    centroid_lon: Mapped[float] = mapped_column(Float)
    centroid_geom: Mapped[Optional[object]] = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    complaint_count: Mapped[int] = mapped_column(Integer, default=1)
    probable_cause: Mapped[str] = mapped_column(Text)
    cause_confidence: Mapped[float] = mapped_column(Float, default=0.65)
    algorithm: Mapped[str] = mapped_column(String(64), default="DBSCAN_TFIDF_GEO")
    estimated_cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    cost_source_type: Mapped[str] = mapped_column(String(64), default="TN_PWD_SOR_2025_26_DERIVED_ESTIMATE")
    impact_score: Mapped[float] = mapped_column(Float, default=0.0)
    impact_per_rupee: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), default="OPEN")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_number: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    citizen_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    ward_id: Mapped[Optional[int]] = mapped_column(ForeignKey("wards.id"), nullable=True, index=True)
    cluster_id: Mapped[Optional[int]] = mapped_column(ForeignKey("complaint_clusters.id"), nullable=True, index=True)
    primary_department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(8), default="ta")
    severity: Mapped[str] = mapped_column(String(24), default="MEDIUM", index=True)
    status: Mapped[str] = mapped_column(String(32), default="SUBMITTED", index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    location: Mapped[object] = mapped_column(Geography("POINT", srid=4326))
    address_text: Mapped[str] = mapped_column(String(255), default="")
    privacy_location_blurred: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_given: Mapped[bool] = mapped_column(Boolean, default=True)
    media_urls_json: Mapped[list] = mapped_column(JSON, default=list)
    voice_note_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    image_phash: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    exif_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exif_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exif_timestamp: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(24), default="UNVERIFIED", index=True)  # VERIFIED, UNVERIFIED, CONTRADICTED
    verification_notes: Mapped[str] = mapped_column(Text, default="")
    is_flagged_suspicious: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_marked_fake_plagiarism: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    priority_weight: Mapped[float] = mapped_column(Float, default=1.0, index=True)
    ping_pong_count: Mapped[int] = mapped_column(Integer, default=0)
    is_ping_pong_flagged: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    data_origin: Mapped[str] = mapped_column(String(48), default="REAL_CITIZEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("idx_complaints_location_gist", "location", postgresql_using="gist"),
    )


class ComplaintAssignment(Base):
    __tablename__ = "complaint_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), index=True)
    assigned_worker_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    role_type: Mapped[str] = mapped_column(String(24), default="LEAD")  # LEAD, SUPPORTING
    subtask_title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ComplaintTransfer(Base):
    __tablename__ = "complaint_transfers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    assignment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("complaint_assignments.id"), nullable=True)
    from_department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), index=True)
    to_department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action_type: Mapped[str] = mapped_column(String(32))  # TRANSFER, REJECTION, ADMIN_REASSIGN
    reason: Mapped[str] = mapped_column(Text)
    transfer_index: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OwnershipDispute(Base):
    __tablename__ = "ownership_disputes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    raised_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    candidate_departments_json: Mapped[list] = mapped_column(JSON, default=list)
    ai_recommended_dept_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    ai_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    ai_reasoning: Mapped[str] = mapped_column(Text, default="")
    nearby_assets_json: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="OPEN", index=True)  # OPEN, APPROVED, OVERRIDDEN
    resolved_by_admin_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    final_department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    admin_decision_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class ComplaintEvidence(Base):
    """Per-complaint scoped evidence storage; always retrieved by complaint_id."""
    __tablename__ = "complaint_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    uploader_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    uploader_role: Mapped[str] = mapped_column(String(24))  # PUBLIC, WORKER, ADMIN_OFFICER
    evidence_role: Mapped[str] = mapped_column(String(32), index=True)  # BEFORE, AFTER, BEFORE_VIDEO, BEFORE_VIDEO_FRAME, VOICE_NOTE
    file_url: Mapped[str] = mapped_column(String(300))
    original_filename: Mapped[str] = mapped_column(String(200), default="")
    mime_type: Mapped[str] = mapped_column(String(80), default="image/jpeg")
    phash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    exif_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exif_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exif_timestamp: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    clip_category_match_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    clip_top_label: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RepairProof(Base):
    __tablename__ = "repair_proofs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    assignment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("complaint_assignments.id"), nullable=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    before_evidence_id: Mapped[Optional[int]] = mapped_column(ForeignKey("complaint_evidence.id"), nullable=True)
    after_evidence_id: Mapped[Optional[int]] = mapped_column(ForeignKey("complaint_evidence.id"), nullable=True)
    before_image_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    after_image_url: Mapped[str] = mapped_column(String(255))
    after_phash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    ssim_similarity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    histogram_diff: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exif_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exif_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exif_timestamp: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    distance_from_complaint_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    image_match_result: Mapped[str] = mapped_column(String(40), default="UNCERTAIN")
    problem_resolution_result: Mapped[str] = mapped_column(String(40), default="UNCERTAIN")
    before_category_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    after_resolved_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    scene_continuity_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    verification_result: Mapped[str] = mapped_column(String(32), default="MANUAL_REVIEW")
    verification_reason: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    privacy_blurred: Mapped[bool] = mapped_column(Boolean, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CitizenConfirmation(Base):
    __tablename__ = "citizen_confirmations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    citizen_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    confirmed: Mapped[bool] = mapped_column(Boolean)
    rating: Mapped[int] = mapped_column(Integer, default=5)
    feedback: Mapped[str] = mapped_column(Text, default="")
    dispute_image_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CostTable(Base):
    __tablename__ = "cost_tables"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(80), index=True)
    description: Mapped[str] = mapped_column(String(255))
    unit: Mapped[str] = mapped_column(String(48))
    base_unit_cost_inr: Mapped[float] = mapped_column(Float)
    coimbatore_uplift_pct: Mapped[float] = mapped_column(Float, default=10.0)
    gst_overheads_pct: Mapped[float] = mapped_column(Float, default=18.0)
    effective_unit_cost_inr: Mapped[float] = mapped_column(Float)
    typical_cluster_units: Mapped[float] = mapped_column(Float, default=1.0)
    cost_source_type: Mapped[str] = mapped_column(String(64))
    source_reference: Mapped[str] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RainfallRecord(Base):
    __tablename__ = "rainfall_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    observed_date: Mapped[date] = mapped_column(Date, unique=True, index=True)
    precipitation_mm: Mapped[float] = mapped_column(Float, default=0.0)
    rain_mm: Mapped[float] = mapped_column(Float, default=0.0)
    precipitation_hours: Mapped[float] = mapped_column(Float, default=0.0)
    temp_max_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temp_min_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    monsoon_season: Mapped[str] = mapped_column(String(24), index=True)
    rolling_7d_rain_mm: Mapped[float] = mapped_column(Float, default=0.0)
    heavy_rain_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    source_dataset: Mapped[str] = mapped_column(String(200))


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    actor_role: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(48))
    entity_id: Mapped[str] = mapped_column(String(64))
    details_json: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    complaint_id: Mapped[Optional[int]] = mapped_column(ForeignKey("complaints.id"), nullable=True)
    notification_type: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(180))
    title_ta: Mapped[str] = mapped_column(String(180))
    message: Mapped[str] = mapped_column(Text)
    message_ta: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
