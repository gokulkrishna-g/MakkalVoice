"""Complaint submission, nearby GIS lookup, multi-department assignment, worker transfer/ping-pong, repair proof, and citizen confirmation routes."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.models import (
    AuditLog,
    CitizenConfirmation,
    Complaint,
    ComplaintAssignment,
    ComplaintEvidence,
    ComplaintTransfer,
    CostTable,
    Department,
    Notification,
    OwnershipDispute,
    RepairProof,
    User,
    Ward,
)
from app.schemas.schemas import CitizenConfirmIn, MultiDepartmentAssignIn, WorkerTransferIn
from app.services.ownership_service import analyze_ownership, detect_ward_for_point, find_nearby_assets
from app.services.vision_service import (
    analyze_image_against_complaint,
    apply_privacy_blur,
    check_complaint_image_integrity,
    compare_before_after_images,
    extract_image_forensics,
    extract_video_first_frame,
)

router = APIRouter(prefix="/api/complaints", tags=["Complaints"])

ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_MEDIA_EXT = ALLOWED_IMAGE_EXT | {".mp4", ".webm", ".ogg", ".mp3", ".wav", ".m4a"}
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB


def _save_upload(file: UploadFile, subdir: str, apply_blur: bool = False) -> tuple[str, Path]:
    ext = Path(file.filename or "upload.jpg").suffix.lower()
    if ext not in ALLOWED_MEDIA_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported file extension: {ext}")
    content = file.file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds 15 MB limit")
    if len(content) < 32:
        raise HTTPException(status_code=400, detail="Uploaded file is empty or corrupted")

    out_dir = Path(settings.UPLOAD_DIR) / subdir
    out_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(4)}{ext}"
    dst = out_dir / fname
    dst.write_bytes(content)

    if apply_blur and ext in ALLOWED_IMAGE_EXT:
        apply_privacy_blur(dst, dst)

    return f"/uploads/{subdir}/{fname}", dst


def _all_known_categories(db: Session) -> list[str]:
    cats = set(db.execute(select(CostTable.category)).scalars().all())
    cats.update(db.execute(select(Complaint.category).distinct()).scalars().all())
    return sorted(c for c in cats if c)


def _get_complaint_before_evidence(db: Session, complaint_id: int) -> tuple[Optional[ComplaintEvidence], Optional[Path]]:
    """Strictly retrieve BEFORE image/frame belonging ONLY to complaint_id."""
    ev_rows = db.execute(
        select(ComplaintEvidence)
        .where(
            ComplaintEvidence.complaint_id == complaint_id,
            ComplaintEvidence.evidence_role.in_(["BEFORE", "BEFORE_VIDEO_FRAME"]),
        )
        .order_by(ComplaintEvidence.id.asc())
    ).scalars().all()
    for ev in ev_rows:
        if ev.file_url.startswith("/uploads/"):
            p = Path(settings.UPLOAD_DIR) / ev.file_url.removeprefix("/uploads/")
            if p.exists() and p.suffix.lower() in ALLOWED_IMAGE_EXT:
                return ev, p
    return (ev_rows[0], None) if ev_rows else (None, None)


def _serialize_complaint(c: Complaint, wards: dict[int, Ward], depts: dict[int, Department], mask_private: bool = False, db: Optional[Session] = None) -> dict:
    w = wards.get(c.ward_id) if c.ward_id else None
    d = depts.get(c.primary_department_id) if c.primary_department_id else None
    sla_hours = d.sla_hours if d else 72
    expected_at = (c.created_at + timedelta(hours=sla_hours)).isoformat() if c.created_at else None
    lat = round(c.latitude, 3) if (mask_private and c.privacy_location_blurred) else c.latitude
    lon = round(c.longitude, 3) if (mask_private and c.privacy_location_blurred) else c.longitude
    media_urls = c.media_urls_json or []
    after_image_url = None
    if db is not None:
        ev_urls = db.execute(
            select(ComplaintEvidence.file_url)
            .where(
                ComplaintEvidence.complaint_id == c.id,
                ComplaintEvidence.evidence_role.in_(["BEFORE", "BEFORE_VIDEO", "BEFORE_VIDEO_FRAME"]),
            )
            .order_by(ComplaintEvidence.id.asc())
        ).scalars().all()
        if ev_urls:
            media_urls = list(ev_urls)
        after_image_url = db.execute(
            select(ComplaintEvidence.file_url)
            .where(
                ComplaintEvidence.complaint_id == c.id,
                ComplaintEvidence.evidence_role == "AFTER",
            )
            .order_by(ComplaintEvidence.id.desc())
            .limit(1)
        ).scalar_one_or_none()
    return {
        "id": c.id,
        "ticket_number": c.ticket_number,
        "citizen_id": c.citizen_id,
        "ward_id": c.ward_id,
        "ward_number": w.ward_number if w else None,
        "ward_name": w.ward_name if w else None,
        "zone_name": w.zone_name if w else None,
        "cluster_id": c.cluster_id,
        "primary_department_id": c.primary_department_id,
        "primary_department_name": d.name if d else None,
        "primary_department_name_ta": d.name_ta if d else None,
        "expected_resolution_hours": sla_hours,
        "expected_resolution_at": expected_at,
        "category": c.category,
        "title": c.title,
        "description": c.description,
        "language": c.language,
        "severity": c.severity,
        "status": c.status,
        "latitude": lat,
        "longitude": lon,
        "address_text": c.address_text,
        "privacy_location_blurred": c.privacy_location_blurred,
        "media_urls": media_urls,
        "after_image_url": after_image_url,
        "voice_note_url": c.voice_note_url,
        "image_phash": c.image_phash,
        "exif_lat": c.exif_lat,
        "exif_lon": c.exif_lon,
        "exif_timestamp": c.exif_timestamp,
        "verification_status": c.verification_status,
        "verification_notes": c.verification_notes,
        "is_flagged_suspicious": c.is_flagged_suspicious,
        "is_marked_fake_plagiarism": c.is_marked_fake_plagiarism,
        "priority_weight": c.priority_weight,
        "ping_pong_count": c.ping_pong_count,
        "is_ping_pong_flagged": c.is_ping_pong_flagged,
        "is_synthetic": c.is_synthetic,
        "data_origin": c.data_origin,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "closed_at": c.closed_at.isoformat() if c.closed_at else None,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def submit_complaint(
    request: Request,
    category: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    language: str = Form(default="ta"),
    severity: str = Form(default="MEDIUM"),
    address_text: str = Form(default=""),
    privacy_location_blurred: bool = Form(default=False),
    consent_given: bool = Form(default=True),
    photo: Optional[UploadFile] = File(default=None),
    voice_note: Optional[UploadFile] = File(default=None),
    video: Optional[UploadFile] = File(default=None),
    user: User = Depends(require_roles("PUBLIC", "ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    if not consent_given:
        raise HTTPException(status_code=400, detail="Explicit evidence upload consent is required.")
    if not (10.80 <= latitude <= 11.20 and 76.75 <= longitude <= 77.15):
        raise HTTPException(status_code=400, detail="Coordinates must lie within Coimbatore pilot region.")

    ward = detect_ward_for_point(db, latitude, longitude)
    ownership = analyze_ownership(db, title=title, description=description, category=category, lat=latitude, lon=longitude)
    lead_dept_id = ownership["recommended_department"]["department_id"]

    seq = (db.execute(select(func.count(Complaint.id))).scalar() or 0) + 1
    ticket_num = f"MV-CBE-{datetime.now(timezone.utc).year}-{seq:04d}-{secrets.token_hex(2).upper()}"
    now = datetime.now(timezone.utc)

    strikes = int(user.plagiarism_strikes or 0)
    focus_weight = float(user.focus_priority_score if user.focus_priority_score is not None else 1.0)
    req_sev = severity.upper() if severity.upper() in ("LOW", "MEDIUM", "HIGH", "CRITICAL") else "MEDIUM"
    if strikes >= 2 and req_sev in ("HIGH", "CRITICAL"):
        req_sev = "LOW"
    elif strikes == 1 and req_sev == "CRITICAL":
        req_sev = "MEDIUM"

    comp = Complaint(
        ticket_number=ticket_num,
        citizen_id=user.id,
        ward_id=ward.id if ward else None,
        primary_department_id=lead_dept_id,
        category=category,
        title=title.strip(),
        description=description.strip(),
        language=language if language in ("ta", "en") else "ta",
        severity=req_sev,
        status="ASSIGNED",
        latitude=latitude,
        longitude=longitude,
        location=from_shape(Point(longitude, latitude), srid=4326),
        address_text=address_text or (f"{ward.ward_name}, {ward.zone_name}" if ward else "Coimbatore"),
        privacy_location_blurred=privacy_location_blurred,
        consent_given=consent_given,
        media_urls_json=[],
        voice_note_url=None,
        verification_status="MANUAL_REVIEW",
        verification_notes="No photograph attached.",
        is_flagged_suspicious=False,
        is_marked_fake_plagiarism=False,
        priority_weight=focus_weight,
        is_synthetic=False,
        data_origin="REAL_CITIZEN",
        created_at=now,
        updated_at=now,
    )
    db.add(comp)
    db.flush()  # Obtain comp.id so all evidence is physically & relationally scoped to comp.id

    media_urls: list[str] = []
    phash = None
    exif_lat = None
    exif_lon = None
    exif_ts = None
    ver_info = {
        "verification_status": "MANUAL_REVIEW",
        "is_flagged_suspicious": False,
        "notes": "No photograph attached.",
    }
    all_cats = _all_known_categories(db)
    if category not in all_cats:
        all_cats.append(category)

    if photo and photo.filename:
        url, saved_path = _save_upload(photo, f"complaints/{comp.id}/before", apply_blur=privacy_location_blurred)
        media_urls.append(url)
        if saved_path.suffix.lower() in ALLOWED_IMAGE_EXT:
            forensics = extract_image_forensics(saved_path)
            phash = forensics["phash"]
            exif_lat = forensics["exif_lat"]
            exif_lon = forensics["exif_lon"]
            exif_ts = forensics["exif_timestamp"]
            cat_check = analyze_image_against_complaint(saved_path, category, title, description, all_cats)
            ver_info = check_complaint_image_integrity(db, phash, latitude, longitude, exif_lat, exif_lon, category_check=cat_check)
            db.add(ComplaintEvidence(
                complaint_id=comp.id,
                uploader_user_id=user.id,
                uploader_role=user.role,
                evidence_role="BEFORE",
                file_url=url,
                original_filename=photo.filename or "",
                mime_type=photo.content_type or "image/jpeg",
                phash=phash,
                exif_lat=exif_lat,
                exif_lon=exif_lon,
                exif_timestamp=exif_ts,
                clip_category_match_score=cat_check.get("target_match_score"),
                clip_top_label=cat_check.get("top_label"),
                is_synthetic=False,
                created_at=now,
            ))

    if video and video.filename:
        vurl, vpath = _save_upload(video, f"complaints/{comp.id}/before_video")
        media_urls.append(vurl)
        db.add(ComplaintEvidence(
            complaint_id=comp.id,
            uploader_user_id=user.id,
            uploader_role=user.role,
            evidence_role="BEFORE_VIDEO",
            file_url=vurl,
            original_filename=video.filename or "",
            mime_type=video.content_type or "video/mp4",
            is_synthetic=False,
            created_at=now,
        ))
        frame_path = vpath.with_suffix(".frame.jpg")
        extracted = extract_video_first_frame(vpath, frame_path)
        if extracted:
            furl = f"/uploads/complaints/{comp.id}/before_video/{extracted.name}"
            media_urls.append(furl)
            fforensics = extract_image_forensics(extracted)
            fcat = analyze_image_against_complaint(extracted, category, title, description, all_cats)
            db.add(ComplaintEvidence(
                complaint_id=comp.id,
                uploader_user_id=user.id,
                uploader_role=user.role,
                evidence_role="BEFORE_VIDEO_FRAME",
                file_url=furl,
                original_filename=extracted.name,
                mime_type="image/jpeg",
                phash=fforensics["phash"],
                clip_category_match_score=fcat.get("target_match_score"),
                clip_top_label=fcat.get("top_label"),
                is_synthetic=False,
                created_at=now,
            ))

    voice_url = None
    if voice_note and voice_note.filename:
        voice_url, _ = _save_upload(voice_note, f"complaints/{comp.id}/voice")
        db.add(ComplaintEvidence(
            complaint_id=comp.id,
            uploader_user_id=user.id,
            uploader_role=user.role,
            evidence_role="VOICE_NOTE",
            file_url=voice_url,
            original_filename=voice_note.filename or "",
            mime_type=voice_note.content_type or "audio/mpeg",
            is_synthetic=False,
            created_at=now,
        ))

    comp.media_urls_json = media_urls
    comp.voice_note_url = voice_url
    comp.image_phash = phash
    comp.exif_lat = exif_lat
    comp.exif_lon = exif_lon
    comp.exif_timestamp = exif_ts
    comp.verification_status = ver_info["verification_status"]
    notes_txt = ver_info["notes"]
    if strikes > 0:
        notes_txt = f"{notes_txt} [Reduced triage focus: {focus_weight:.0%} due to {strikes} verified fake/plagiarism strike(s)]".strip()
    comp.verification_notes = notes_txt
    comp.is_flagged_suspicious = ver_info["is_flagged_suspicious"]

    # Assign lead department (+ worker in that dept if available)
    lead_sla = int(ownership["recommended_department"].get("sla_hours") or 72)
    dept_worker = db.execute(
        select(User).where(User.role == "WORKER", User.department_id == lead_dept_id, User.is_active == True).limit(1)
    ).scalar_one_or_none()
    db.add(ComplaintAssignment(
        complaint_id=comp.id,
        department_id=lead_dept_id,
        assigned_worker_id=dept_worker.id if dept_worker else None,
        role_type="LEAD",
        subtask_title=f"Lead remediation: {category}",
        status="PENDING",
        due_at=now + timedelta(hours=lead_sla),
    ))

    # Supporting department if strong multi-department signal
    if ownership.get("multi_department_suggested") and ownership.get("supporting_department"):
        sup_id = ownership["supporting_department"]["department_id"]
        if sup_id != lead_dept_id:
            sup_worker = db.execute(
                select(User).where(User.role == "WORKER", User.department_id == sup_id, User.is_active == True).limit(1)
            ).scalar_one_or_none()
            db.add(ComplaintAssignment(
                complaint_id=comp.id,
                department_id=sup_id,
                assigned_worker_id=sup_worker.id if sup_worker else None,
                role_type="SUPPORTING",
                subtask_title=f"Supporting inspection: {ownership['supporting_department']['department_name']}",
                status="PENDING",
                due_at=now + timedelta(hours=lead_sla),
            ))

    if dept_worker:
        db.add(Notification(
            user_id=dept_worker.id,
            complaint_id=comp.id,
            notification_type="ASSIGNMENT",
            title=f"New Task Assigned: {ticket_num}",
            title_ta=f"புதிய பணி ஒதுக்கீடு: {ticket_num}",
            message=f"{title} ({comp.address_text})",
            message_ta=f"{title} ({comp.address_text})",
        ))
    db.add(Notification(
        user_id=user.id,
        complaint_id=comp.id,
        notification_type="STATUS_UPDATE",
        title=f"Complaint Registered: {ticket_num}",
        title_ta=f"புகார் பதிவு செய்யப்பட்டது: {ticket_num}",
        message=f"Routed to {ownership['recommended_department']['department_name']} (expected within {lead_sla} hours; confidence {ownership['recommended_department']['confidence']:.0%}).",
        message_ta=f"{ownership['recommended_department']['department_name_ta']} பிரிவுக்கு அனுப்பப்பட்டது ({lead_sla} மணி நேரத்திற்குள் தீர்வு எதிர்பார்க்கப்படுகிறது).",
    ))
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_role=user.role,
        action="COMPLAINT_CREATED",
        entity_type="COMPLAINT",
        entity_id=ticket_num,
        details_json={"category": category, "lead_dept": ownership["recommended_department"]["department_code"], "suspicious": ver_info["is_flagged_suspicious"]},
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    db.refresh(comp)

    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}
    res = _serialize_complaint(comp, wards, depts)
    res["ownership_analysis"] = ownership
    return res


@router.get("")
def list_complaints(
    ward_id: Optional[int] = None,
    department_id: Optional[int] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    category: Optional[str] = None,
    mine: bool = False,
    limit: int = Query(default=100, le=300),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Complaint)
    if mine:
        stmt = stmt.where(Complaint.citizen_id == user.id)
    if ward_id is not None:
        stmt = stmt.where(Complaint.ward_id == ward_id)
    if department_id is not None:
        stmt = stmt.where(Complaint.primary_department_id == department_id)
    if status_filter:
        stmt = stmt.where(Complaint.status == status_filter)
    if category:
        stmt = stmt.where(Complaint.category == category)

    # Workers see tasks assigned to their department (unless filtering explicitly or admin)
    if user.role == "WORKER" and user.department_id and not mine:
        assigned_comp_ids = select(ComplaintAssignment.complaint_id).where(
            ComplaintAssignment.department_id == user.department_id
        )
        stmt = stmt.where(
            (Complaint.primary_department_id == user.department_id) | (Complaint.id.in_(assigned_comp_ids))
        )

    order_cols = (Complaint.created_at.desc(),) if mine else (Complaint.priority_weight.desc(), Complaint.created_at.desc())
    rows = db.execute(stmt.order_by(*order_cols).limit(limit)).scalars().all()
    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}
    mask = user.role == "PUBLIC"
    return [_serialize_complaint(c, wards, depts, mask_private=(mask and c.citizen_id != user.id), db=db) for c in rows]


@router.get("/nearby")
def get_nearby_complaints(
    lat: float = 11.0168,
    lon: float = 76.9558,
    radius_m: float = Query(default=3500.0, le=25000.0),
    db: Session = Depends(get_db),
):
    """Public nearby complaints query using PostGIS ST_DWithin with privacy-blurred coordinates."""
    sql = text("""
        SELECT id, ST_Distance(location, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography) AS dist_m
        FROM complaints
        WHERE ST_DWithin(location, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :rad)
        ORDER BY dist_m ASC
        LIMIT 100
    """)
    id_dists = db.execute(sql, {"lat": lat, "lon": lon, "rad": radius_m}).all()
    ids = [r[0] for r in id_dists]
    dist_map = {r[0]: round(float(r[1]), 1) for r in id_dists}
    if not ids:
        return []
    comps = db.execute(select(Complaint).where(Complaint.id.in_(ids))).scalars().all()
    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}
    out = []
    for c in comps:
        item = _serialize_complaint(c, wards, depts, mask_private=True)
        item["distance_m"] = dist_map.get(c.id)
        out.append(item)
    out.sort(key=lambda x: x["distance_m"] or 0)
    return out


@router.get("/{complaint_id}")
def get_complaint_detail(
    complaint_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")

    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}
    data = _serialize_complaint(c, wards, depts, mask_private=(user.role == "PUBLIC" and c.citizen_id != user.id), db=db)

    ev_rows = db.execute(
        select(ComplaintEvidence).where(ComplaintEvidence.complaint_id == c.id).order_by(ComplaintEvidence.id.asc())
    ).scalars().all()
    data["evidence"] = [
        {
            "id": ev.id,
            "complaint_id": ev.complaint_id,
            "uploader_role": ev.uploader_role,
            "evidence_role": ev.evidence_role,
            "file_url": ev.file_url,
            "original_filename": ev.original_filename,
            "exif_lat": ev.exif_lat,
            "exif_lon": ev.exif_lon,
            "exif_timestamp": ev.exif_timestamp,
            "clip_category_match_score": ev.clip_category_match_score,
            "clip_top_label": ev.clip_top_label,
            "created_at": ev.created_at.isoformat(),
        }
        for ev in ev_rows
    ]

    assignments = db.execute(
        select(ComplaintAssignment).where(ComplaintAssignment.complaint_id == c.id).order_by(ComplaintAssignment.id)
    ).scalars().all()
    transfers = db.execute(
        select(ComplaintTransfer).where(ComplaintTransfer.complaint_id == c.id).order_by(ComplaintTransfer.transfer_index)
    ).scalars().all()
    proofs = db.execute(
        select(RepairProof).where(RepairProof.complaint_id == c.id).order_by(RepairProof.created_at.desc())
    ).scalars().all()
    confirmations = db.execute(
        select(CitizenConfirmation).where(CitizenConfirmation.complaint_id == c.id).order_by(CitizenConfirmation.created_at.desc())
    ).scalars().all()
    disputes = db.execute(
        select(OwnershipDispute).where(OwnershipDispute.complaint_id == c.id).order_by(OwnershipDispute.created_at.desc())
    ).scalars().all()

    data["assignments"] = [
        {
            "id": a.id,
            "department_id": a.department_id,
            "department_name": depts[a.department_id].name if a.department_id in depts else "",
            "department_name_ta": depts[a.department_id].name_ta if a.department_id in depts else "",
            "assigned_worker_id": a.assigned_worker_id,
            "role_type": a.role_type,
            "subtask_title": a.subtask_title,
            "status": a.status,
            "due_at": a.due_at.isoformat() if a.due_at else None,
            "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        }
        for a in assignments
    ]
    data["transfers"] = [
        {
            "id": t.id,
            "from_department": depts[t.from_department_id].name if t.from_department_id in depts else "",
            "to_department": depts[t.to_department_id].name if t.to_department_id and t.to_department_id in depts else None,
            "action_type": t.action_type,
            "reason": t.reason,
            "transfer_index": t.transfer_index,
            "created_at": t.created_at.isoformat(),
        }
        for t in transfers
    ]
    proof_users = {
        u.id: u
        for u in db.execute(select(User).where(User.id.in_([p.worker_id for p in proofs]))).scalars().all()
    } if proofs else {}
    data["repair_proofs"] = [
        {
            "id": p.id,
            "complaint_id": p.complaint_id,
            "submitted_by_role": proof_users[p.worker_id].role if p.worker_id in proof_users else "WORKER",
            "submitted_by_name": proof_users[p.worker_id].full_name if p.worker_id in proof_users else "Field Worker",
            "before_evidence_id": p.before_evidence_id,
            "after_evidence_id": p.after_evidence_id,
            "before_image_url": p.before_image_url,
            "after_image_url": p.after_image_url,
            "ssim_similarity": p.ssim_similarity,
            "histogram_diff": p.histogram_diff,
            "distance_from_complaint_m": p.distance_from_complaint_m,
            "image_match_result": p.image_match_result,
            "problem_resolution_result": p.problem_resolution_result,
            "before_category_score": p.before_category_score,
            "after_resolved_score": p.after_resolved_score,
            "scene_continuity_score": p.scene_continuity_score,
            "verification_result": p.verification_result,
            "verification_reason": p.verification_reason,
            "notes": p.notes,
            "is_synthetic": p.is_synthetic,
            "created_at": p.created_at.isoformat(),
        }
        for p in proofs
    ]
    data["citizen_confirmations"] = [
        {
            "id": cf.id,
            "confirmed": cf.confirmed,
            "rating": cf.rating,
            "feedback": cf.feedback,
            "created_at": cf.created_at.isoformat(),
        }
        for cf in confirmations
    ]
    data["ownership_disputes"] = [
        {
            "id": od.id,
            "status": od.status,
            "ai_recommended_dept_id": od.ai_recommended_dept_id,
            "ai_confidence": od.ai_confidence,
            "ai_reasoning": od.ai_reasoning,
        }
        for od in disputes
    ]
    data["nearby_assets"] = find_nearby_assets(db, c.latitude, c.longitude, radius_m=300.0, limit=8)
    data["ownership_analysis"] = analyze_ownership(db, c.title, c.description, c.category, c.latitude, c.longitude)
    return data


@router.post("/{complaint_id}/assign")
def assign_multi_department(
    complaint_id: int,
    body: MultiDepartmentAssignIn,
    request: Request,
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")

    now = datetime.now(timezone.utc)
    # Supersede any prior open assignments when admin issues a multi-department plan
    prior_assigns = db.execute(
        select(ComplaintAssignment).where(
            ComplaintAssignment.complaint_id == c.id,
            ComplaintAssignment.status.in_(["PENDING", "ACCEPTED", "IN_PROGRESS"]),
        )
    ).scalars().all()
    for pa in prior_assigns:
        pa.status = "SUPERSEDED"

    c.primary_department_id = body.lead_department_id
    c.status = "ASSIGNED"
    c.updated_at = now

    lead_worker = db.execute(
        select(User).where(User.role == "WORKER", User.department_id == body.lead_department_id, User.is_active == True).limit(1)
    ).scalar_one_or_none()
    db.add(ComplaintAssignment(
        complaint_id=c.id,
        department_id=body.lead_department_id,
        assigned_worker_id=lead_worker.id if lead_worker else None,
        role_type="LEAD",
        subtask_title=body.lead_subtask,
        status="PENDING",
        due_at=now + timedelta(hours=72),
    ))
    for sup in body.supporting_departments:
        w = db.get(User, sup.assigned_worker_id) if sup.assigned_worker_id else db.execute(
            select(User).where(User.role == "WORKER", User.department_id == sup.department_id, User.is_active == True).limit(1)
        ).scalar_one_or_none()
        db.add(ComplaintAssignment(
            complaint_id=c.id,
            department_id=sup.department_id,
            assigned_worker_id=w.id if w else None,
            role_type="SUPPORTING",
            subtask_title=sup.subtask_title,
            status="PENDING",
            due_at=now + timedelta(hours=72),
        ))

    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_role=admin.role,
        action="MULTI_DEPARTMENT_ASSIGNED",
        entity_type="COMPLAINT",
        entity_id=c.ticket_number,
        details_json={"lead_dept": body.lead_department_id, "supporting_count": len(body.supporting_departments)},
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"message": "Multi-department assignments created", "complaint_id": c.id}


@router.post("/{complaint_id}/start-work")
def worker_start_work(
    complaint_id: int,
    request: Request,
    worker: User = Depends(require_roles("WORKER", "ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    now = datetime.now(timezone.utc)
    if c.status in ("SUBMITTED", "ASSIGNED", "DISPUTED"):
        c.status = "IN_PROGRESS"
    c.updated_at = now
    dept_id = worker.department_id or c.primary_department_id
    assign = db.execute(
        select(ComplaintAssignment)
        .where(ComplaintAssignment.complaint_id == c.id, ComplaintAssignment.department_id == dept_id)
        .order_by(ComplaintAssignment.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if assign and assign.status in ("PENDING", "ACCEPTED"):
        assign.status = "IN_PROGRESS"
        assign.assigned_worker_id = assign.assigned_worker_id or worker.id
    db.add(AuditLog(
        actor_user_id=worker.id,
        actor_role=worker.role,
        action="WORKER_STARTED_WORK",
        entity_type="COMPLAINT",
        entity_id=c.ticket_number,
        details_json={"department_id": dept_id},
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"complaint_id": c.id, "ticket_number": c.ticket_number, "status": c.status}


@router.post("/{complaint_id}/worker-action")
def worker_transfer_or_reject(
    complaint_id: int,
    body: WorkerTransferIn,
    request: Request,
    worker: User = Depends(require_roles("WORKER", "ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")

    from_dept_id = worker.department_id or c.primary_department_id
    if not from_dept_id:
        raise HTTPException(status_code=400, detail="Source department cannot be determined")

    now = datetime.now(timezone.utc)
    c.ping_pong_count += 1
    t_idx = c.ping_pong_count
    is_ping_pong = t_idx > 2
    if is_ping_pong:
        c.is_ping_pong_flagged = True
        c.status = "PING_PONG_FLAGGED"
    else:
        c.status = "DISPUTED" if body.action_type == "REJECTION" else "ASSIGNED"

    # Mark worker's active assignment as transferred/rejected
    active_assign = db.execute(
        select(ComplaintAssignment)
        .where(ComplaintAssignment.complaint_id == c.id, ComplaintAssignment.department_id == from_dept_id)
        .order_by(ComplaintAssignment.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if active_assign:
        active_assign.status = "REJECTED" if body.action_type == "REJECTION" else "TRANSFERRED"

    db.add(ComplaintTransfer(
        complaint_id=c.id,
        assignment_id=active_assign.id if active_assign else None,
        from_department_id=from_dept_id,
        to_department_id=body.to_department_id,
        actor_user_id=worker.id,
        action_type=body.action_type,
        reason=body.reason.strip(),
        transfer_index=t_idx,
        created_at=now,
    ))

    if body.to_department_id and not is_ping_pong:
        c.primary_department_id = body.to_department_id
        next_w = db.execute(
            select(User).where(User.role == "WORKER", User.department_id == body.to_department_id, User.is_active == True).limit(1)
        ).scalar_one_or_none()
        db.add(ComplaintAssignment(
            complaint_id=c.id,
            department_id=body.to_department_id,
            assigned_worker_id=next_w.id if next_w else None,
            role_type="LEAD",
            subtask_title=f"Transferred from dept #{from_dept_id}: {c.category}",
            status="PENDING",
            due_at=now + timedelta(hours=48),
        ))

    # Open AI Ownership Dispute whenever rejected OR ping-pong (>2 transfers)
    if body.action_type == "REJECTION" or is_ping_pong:
        analysis = analyze_ownership(db, c.title, c.description, c.category, c.latitude, c.longitude)
        existing_open = db.execute(
            select(OwnershipDispute).where(OwnershipDispute.complaint_id == c.id, OwnershipDispute.status == "OPEN")
        ).scalar_one_or_none()
        if not existing_open:
            db.add(OwnershipDispute(
                complaint_id=c.id,
                raised_by_user_id=worker.id,
                candidate_departments_json=analysis["candidates"],
                ai_recommended_dept_id=analysis["recommended_department"]["department_id"],
                ai_confidence=analysis["recommended_department"]["confidence"],
                ai_reasoning=analysis["reasoning_summary"],
                nearby_assets_json=analysis["nearby_assets"],
                status="OPEN",
            ))

        # Alert all admins
        admins = db.execute(select(User).where(User.role == "ADMIN_OFFICER")).scalars().all()
        for adm in admins:
            db.add(Notification(
                user_id=adm.id,
                complaint_id=c.id,
                notification_type="PING_PONG_ALERT" if is_ping_pong else "DISPUTE_ALERT",
                title=f"{'Ping-Pong (>2 Transfers)' if is_ping_pong else 'Ownership Dispute'}: {c.ticket_number}",
                title_ta=f"{'பலமுறை மாற்ற எச்சரிக்கை' if is_ping_pong else 'துறை உரிமை முரண்பாடு'}: {c.ticket_number}",
                message=f"Reason: {body.reason}. AI recommends {analysis['recommended_department']['department_name']} ({analysis['recommended_department']['confidence']:.0%}).",
                message_ta=f"காரணம்: {body.reason}.",
            ))

    c.updated_at = now
    db.add(AuditLog(
        actor_user_id=worker.id,
        actor_role=worker.role,
        action=f"WORKER_{body.action_type}",
        entity_type="COMPLAINT",
        entity_id=c.ticket_number,
        details_json={"ping_pong_count": t_idx, "is_ping_pong_flagged": is_ping_pong, "reason": body.reason},
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "ticket_number": c.ticket_number,
        "status": c.status,
        "ping_pong_count": c.ping_pong_count,
        "is_ping_pong_flagged": c.is_ping_pong_flagged,
    }


def _process_after_proof_upload(
    db: Session,
    c: Complaint,
    actor: User,
    after_photo: UploadFile,
    notes: str,
    privacy_blurred: bool,
    request: Request,
    is_worker_submission: bool,
) -> dict:
    after_url, after_path = _save_upload(after_photo, f"complaints/{c.id}/after", apply_blur=privacy_blurred)
    if after_path.suffix.lower() not in ALLOWED_IMAGE_EXT:
        raise HTTPException(status_code=400, detail="Repair proof must be an image file (.jpg, .png, .webp)")

    before_ev, before_path = _get_complaint_before_evidence(db, c.id)
    before_url = before_ev.file_url if before_ev else None

    all_cats = _all_known_categories(db)
    comp_res = compare_before_after_images(
        before_path=before_path,
        after_path=after_path,
        complaint_lat=c.latitude,
        complaint_lon=c.longitude,
        complaint_category=c.category,
        complaint_title=c.title,
        complaint_description=c.description,
        all_categories=all_cats,
    )
    now = datetime.now(timezone.utc)

    after_ev = ComplaintEvidence(
        complaint_id=c.id,
        uploader_user_id=actor.id,
        uploader_role=actor.role,
        evidence_role="AFTER",
        file_url=after_url,
        original_filename=after_photo.filename or "",
        mime_type=after_photo.content_type or "image/jpeg",
        phash=comp_res["phash"],
        exif_lat=comp_res["exif_lat"],
        exif_lon=comp_res["exif_lon"],
        exif_timestamp=comp_res["exif_timestamp"],
        clip_category_match_score=comp_res.get("after_resolved_score"),
        clip_top_label=comp_res.get("image_match_result"),
        is_synthetic=False,
        created_at=now,
    )
    db.add(after_ev)
    db.flush()

    assign = None
    all_done = False
    if is_worker_submission:
        assign = db.execute(
            select(ComplaintAssignment)
            .where(
                ComplaintAssignment.complaint_id == c.id,
                ComplaintAssignment.department_id == (actor.department_id or c.primary_department_id),
            )
            .order_by(ComplaintAssignment.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        if assign and comp_res["verification_result"] in ("ELIGIBLE_FOR_VERIFICATION", "MANUAL_REVIEW"):
            assign.status = "COMPLETED"
            assign.completed_at = now

    proof = RepairProof(
        complaint_id=c.id,
        assignment_id=assign.id if assign else None,
        worker_id=actor.id,
        before_evidence_id=before_ev.id if before_ev else None,
        after_evidence_id=after_ev.id,
        before_image_url=before_url,
        after_image_url=after_url,
        after_phash=comp_res["phash"],
        ssim_similarity=comp_res["ssim_similarity"],
        histogram_diff=comp_res["histogram_diff"],
        exif_lat=comp_res["exif_lat"],
        exif_lon=comp_res["exif_lon"],
        exif_timestamp=comp_res["exif_timestamp"],
        distance_from_complaint_m=comp_res["distance_from_complaint_m"],
        image_match_result=comp_res["image_match_result"],
        problem_resolution_result=comp_res["problem_resolution_result"],
        before_category_score=comp_res["before_category_score"],
        after_resolved_score=comp_res["after_resolved_score"],
        scene_continuity_score=comp_res["scene_continuity_score"],
        verification_result=comp_res["verification_result"],
        verification_reason=comp_res["verification_reason"],
        notes=notes if is_worker_submission else f"[Citizen Verification Photo] {notes}",
        privacy_blurred=privacy_blurred,
        is_synthetic=False,
        created_at=now,
    )
    db.add(proof)

    all_assigns = db.execute(
        select(ComplaintAssignment).where(
            ComplaintAssignment.complaint_id == c.id,
            ComplaintAssignment.status.notin_(["REJECTED", "TRANSFERRED", "SUPERSEDED"]),
        )
    ).scalars().all()
    all_done = all(a.status == "COMPLETED" for a in all_assigns)

    c.verification_status = comp_res["verification_result"]
    c.verification_notes = comp_res["verification_reason"]
    if is_worker_submission:
        if comp_res["verification_result"] in ("REJECTED", "NOT_RESOLVED"):
            c.status = "IN_PROGRESS"
        elif all_done:
            c.status = "REPAIR_UPLOADED"
        else:
            c.status = "IN_PROGRESS"
    c.updated_at = now

    if is_worker_submission:
        db.add(Notification(
            user_id=c.citizen_id,
            complaint_id=c.id,
            notification_type="REPAIR_CONFIRMATION",
            title=f"Repair Proof Uploaded for {c.ticket_number}",
            title_ta=f"பழுதுபார்ப்பு ஆதாரம் பதிவேற்றப்பட்டது: {c.ticket_number}",
            message=f"AI Check: {comp_res['verification_result']} — {comp_res['verification_reason']}",
            message_ta=f"சரிபார்ப்பு நிலை: {comp_res['verification_result']}.",
        ))
    db.add(AuditLog(
        actor_user_id=actor.id,
        actor_role=actor.role,
        action="REPAIR_PROOF_UPLOADED" if is_worker_submission else "CITIZEN_AFTER_PROOF_UPLOADED",
        entity_type="COMPLAINT",
        entity_id=c.ticket_number,
        details_json={
            "verification_result": comp_res["verification_result"],
            "image_match_result": comp_res["image_match_result"],
            "problem_resolution_result": comp_res["problem_resolution_result"],
            "ssim": comp_res["ssim_similarity"],
        },
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "complaint_id": c.id,
        "status": c.status,
        "all_subtasks_completed": all_done,
        "verification": comp_res,
        "after_image_url": after_url,
        "before_image_url": before_url,
    }


@router.post("/{complaint_id}/repair-proof")
def upload_repair_proof(
    complaint_id: int,
    request: Request,
    notes: str = Form(default="Repair completed"),
    privacy_blurred: bool = Form(default=False),
    after_photo: UploadFile = File(...),
    worker: User = Depends(require_roles("WORKER", "ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return _process_after_proof_upload(db, c, worker, after_photo, notes, privacy_blurred, request, is_worker_submission=True)


@router.post("/{complaint_id}/citizen-after-proof")
def citizen_upload_after_proof(
    complaint_id: int,
    request: Request,
    notes: str = Form(default="Citizen uploaded after-repair verification photo"),
    privacy_blurred: bool = Form(default=False),
    after_photo: UploadFile = File(...),
    citizen: User = Depends(require_roles("PUBLIC", "ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if citizen.role == "PUBLIC" and c.citizen_id != citizen.id:
        raise HTTPException(status_code=403, detail="Only the reporting citizen can upload after-repair verification photos")
    return _process_after_proof_upload(db, c, citizen, after_photo, notes, privacy_blurred, request, is_worker_submission=False)


@router.post("/{complaint_id}/confirm")
def citizen_confirm_repair(
    complaint_id: int,
    body: CitizenConfirmIn,
    request: Request,
    citizen: User = Depends(require_roles("PUBLIC", "ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if citizen.role == "PUBLIC" and c.citizen_id != citizen.id:
        raise HTTPException(status_code=403, detail="Only the reporting citizen can confirm or dispute this repair")

    active_assigns = db.execute(
        select(ComplaintAssignment).where(
            ComplaintAssignment.complaint_id == c.id,
            ComplaintAssignment.status.notin_(["REJECTED", "TRANSFERRED", "SUPERSEDED"]),
        )
    ).scalars().all()
    latest_proof = db.execute(
        select(RepairProof).where(RepairProof.complaint_id == c.id).order_by(RepairProof.id.desc()).limit(1)
    ).scalar_one_or_none()
    if body.confirmed:
        if not latest_proof:
            raise HTTPException(
                status_code=400,
                detail="Upload an after-repair photo or wait for worker proof before confirming solved.",
            )
        if latest_proof.verification_result in ("REJECTED", "NOT_RESOLVED"):
            raise HTTPException(
                status_code=400,
                detail=f"Cannot close complaint: latest verification result is {latest_proof.verification_result} ({latest_proof.verification_reason}).",
            )
        if latest_proof.verification_result == "MANUAL_REVIEW" and citizen.role != "ADMIN_OFFICER" and c.verification_status not in ("ELIGIBLE_FOR_VERIFICATION", "VERIFIED"):
            raise HTTPException(
                status_code=400,
                detail="Cannot close complaint: evidence is flagged for MANUAL_REVIEW by an officer.",
            )
        if len(active_assigns) > 1 and any(a.status != "COMPLETED" for a in active_assigns):
            raise HTTPException(
                status_code=400,
                detail="Cannot close complaint: supporting department subtasks are still incomplete.",
            )
        for a in active_assigns:
            if a.status != "COMPLETED":
                a.status = "COMPLETED"
                a.completed_at = datetime.now(timezone.utc)

    now = datetime.now(timezone.utc)
    db.add(CitizenConfirmation(
        complaint_id=c.id,
        citizen_id=citizen.id,
        confirmed=body.confirmed,
        rating=body.rating,
        feedback=body.feedback,
        created_at=now,
    ))
    if body.confirmed:
        c.status = "VERIFIED_CLOSED"
        c.verification_status = "VERIFIED_CLOSED"
        c.closed_at = now
    else:
        c.status = "CITIZEN_DISPUTED"
        c.verification_status = "REJECTED"
    c.updated_at = now

    db.add(AuditLog(
        actor_user_id=citizen.id,
        actor_role=citizen.role,
        action="CITIZEN_CONFIRMED_REPAIR" if body.confirmed else "CITIZEN_DISPUTED_REPAIR",
        entity_type="COMPLAINT",
        entity_id=c.ticket_number,
        details_json={"rating": body.rating, "feedback": body.feedback},
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"ticket_number": c.ticket_number, "status": c.status, "verification_status": c.verification_status}
