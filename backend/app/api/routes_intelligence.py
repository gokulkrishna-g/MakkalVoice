"""Admin intelligence, analytics, disputes, clustering, budget simulator, predictive risk, fraud/equity, notifications, and management APIs."""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import get_current_user, hash_password, require_roles
from app.db.session import get_db
from app.models.models import (
    AuditLog,
    Complaint,
    ComplaintAssignment,
    ComplaintCluster,
    ComplaintTransfer,
    CostTable,
    Department,
    Notification,
    OwnershipDispute,
    User,
    Ward,
)
from app.schemas.schemas import (
    BudgetSimIn,
    DepartmentCreateUpdateIn,
    DisputeResolveIn,
    WardCreateUpdateIn,
    WorkerCreateIn,
)
from app.services.analytics_service import (
    compute_fraud_and_equity_audit,
    compute_predictive_risk,
    run_complaint_clustering,
    simulate_budget_priority,
)

router = APIRouter(prefix="/api", tags=["Admin Intelligence & Operations"])


@router.get("/admin/overview")
def admin_overview(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    complaints = db.execute(select(Complaint)).scalars().all()
    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}

    by_status = defaultdict(int)
    by_category = defaultdict(int)
    by_zone = defaultdict(int)
    dept_perf = defaultdict(lambda: {"total": 0, "resolved": 0, "ping_pong": 0})
    for c in complaints:
        by_status[c.status] += 1
        by_category[c.category] += 1
        z = wards[c.ward_id].zone_name if c.ward_id in wards else "Unknown"
        by_zone[z] += 1
        if c.primary_department_id in depts:
            dn = depts[c.primary_department_id].name
            dept_perf[dn]["total"] += 1
            if c.status == "VERIFIED_CLOSED":
                dept_perf[dn]["resolved"] += 1
            if c.is_ping_pong_flagged:
                dept_perf[dn]["ping_pong"] += 1

    open_disputes = db.execute(select(func.count(OwnershipDispute.id)).where(OwnershipDispute.status == "OPEN")).scalar() or 0
    return {
        "kpis": {
            "total_complaints": len(complaints),
            "synthetic_complaints": sum(1 for c in complaints if c.is_synthetic),
            "real_citizen_complaints": sum(1 for c in complaints if not c.is_synthetic),
            "verified_closed": by_status.get("VERIFIED_CLOSED", 0),
            "ping_pong_flagged": sum(1 for c in complaints if c.is_ping_pong_flagged),
            "suspicious_flagged": sum(1 for c in complaints if c.is_flagged_suspicious),
            "open_disputes": open_disputes,
        },
        "by_status": dict(by_status),
        "by_category": dict(by_category),
        "by_zone": dict(by_zone),
        "department_performance": [
            {"department": k, **v} for k, v in sorted(dept_perf.items(), key=lambda kv: -kv[1]["total"])
        ],
    }


@router.get("/admin/heatmap")
def admin_heatmap(
    category: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    verification_status: Optional[str] = None,
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    stmt = select(Complaint)
    if category:
        stmt = stmt.where(Complaint.category == category)
    if status_filter:
        stmt = stmt.where(Complaint.status == status_filter)
    if verification_status:
        stmt = stmt.where(Complaint.verification_status == verification_status)
    rows = db.execute(stmt).scalars().all()
    sev_w = {"LOW": 0.4, "MEDIUM": 0.65, "HIGH": 0.85, "CRITICAL": 1.0}
    return {
        "count": len(rows),
        "points": [
            {
                "id": c.id,
                "ticket_number": c.ticket_number,
                "lat": c.latitude,
                "lon": c.longitude,
                "weight": sev_w.get(c.severity, 0.6),
                "category": c.category,
                "status": c.status,
                "verification_status": c.verification_status,
                "is_synthetic": c.is_synthetic,
            }
            for c in rows
        ],
    }


@router.get("/admin/ping-pong-alerts")
def get_ping_pong_alerts(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    flagged = db.execute(
        select(Complaint).where((Complaint.ping_pong_count > 2) | (Complaint.is_ping_pong_flagged == True)).order_by(Complaint.ping_pong_count.desc())
    ).scalars().all()
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}
    transfers = db.execute(select(ComplaintTransfer).order_by(ComplaintTransfer.transfer_index)).scalars().all()
    tr_by_comp = defaultdict(list)
    rej_stats = defaultdict(int)
    for t in transfers:
        fd = depts[t.from_department_id].name if t.from_department_id in depts else ""
        td = depts[t.to_department_id].name if t.to_department_id and t.to_department_id in depts else None
        tr_by_comp[t.complaint_id].append({
            "index": t.transfer_index,
            "from": fd,
            "to": td,
            "action_type": t.action_type,
            "reason": t.reason,
            "created_at": t.created_at.isoformat(),
        })
        if t.action_type in ("REJECTION", "TRANSFER"):
            rej_stats[fd] += 1

    return {
        "flagged_tickets": [
            {
                "id": c.id,
                "ticket_number": c.ticket_number,
                "title": c.title,
                "category": c.category,
                "status": c.status,
                "ping_pong_count": c.ping_pong_count,
                "transfers": tr_by_comp.get(c.id, []),
            }
            for c in flagged
        ],
        "department_rejection_stats": [
            {"department": k, "count": v} for k, v in sorted(rej_stats.items(), key=lambda kv: -kv[1])
        ],
    }


@router.get("/admin/disputes")
def list_disputes(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    stmt = select(OwnershipDispute).order_by(OwnershipDispute.created_at.desc())
    if status_filter:
        stmt = stmt.where(OwnershipDispute.status == status_filter)
    disputes = db.execute(stmt).scalars().all()
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}
    comps = {c.id: c for c in db.execute(select(Complaint)).scalars().all()}
    return [
        {
            "id": d.id,
            "complaint_id": d.complaint_id,
            "ticket_number": comps[d.complaint_id].ticket_number if d.complaint_id in comps else "",
            "complaint_title": comps[d.complaint_id].title if d.complaint_id in comps else "",
            "category": comps[d.complaint_id].category if d.complaint_id in comps else "",
            "status": d.status,
            "ai_recommended_dept_id": d.ai_recommended_dept_id,
            "ai_recommended_dept_name": depts[d.ai_recommended_dept_id].name if d.ai_recommended_dept_id in depts else None,
            "ai_confidence": d.ai_confidence,
            "ai_reasoning": d.ai_reasoning,
            "candidate_departments": d.candidate_departments_json,
            "nearby_assets": d.nearby_assets_json,
            "final_department_id": d.final_department_id,
            "admin_decision_note": d.admin_decision_note,
            "created_at": d.created_at.isoformat(),
            "resolved_at": d.resolved_at.isoformat() if d.resolved_at else None,
        }
        for d in disputes
    ]


@router.post("/admin/disputes/{dispute_id}/resolve")
def resolve_dispute(
    dispute_id: int,
    body: DisputeResolveIn,
    request: Request,
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    od = db.get(OwnershipDispute, dispute_id)
    if not od:
        raise HTTPException(status_code=404, detail="Ownership dispute not found")
    c = db.get(Complaint, od.complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")

    final_dept_id = body.final_department_id if body.decision == "OVERRIDDEN" and body.final_department_id else od.ai_recommended_dept_id
    if not final_dept_id:
        raise HTTPException(status_code=400, detail="Final department ID is required")

    now = datetime.now(timezone.utc)
    od.status = body.decision
    od.resolved_by_admin_id = admin.id
    od.final_department_id = final_dept_id
    od.admin_decision_note = body.admin_decision_note
    od.resolved_at = now

    c.primary_department_id = final_dept_id
    c.status = "ASSIGNED"
    c.updated_at = now

    prior_assigns = db.execute(
        select(ComplaintAssignment).where(
            ComplaintAssignment.complaint_id == c.id,
            ComplaintAssignment.status.in_(["PENDING", "ACCEPTED", "IN_PROGRESS"]),
        )
    ).scalars().all()
    for pa in prior_assigns:
        pa.status = "SUPERSEDED"

    w = db.execute(
        select(User).where(User.role == "WORKER", User.department_id == final_dept_id, User.is_active == True).limit(1)
    ).scalar_one_or_none()
    db.add(ComplaintAssignment(
        complaint_id=c.id,
        department_id=final_dept_id,
        assigned_worker_id=w.id if w else None,
        role_type="LEAD",
        subtask_title=f"Admin-resolved ownership ({body.decision}): {c.category}",
        status="PENDING",
    ))
    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_role=admin.role,
        action=f"DISPUTE_{body.decision}",
        entity_type="OWNERSHIP_DISPUTE",
        entity_id=str(od.id),
        details_json={"complaint": c.ticket_number, "final_department_id": final_dept_id, "note": body.admin_decision_note},
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {"dispute_id": od.id, "status": od.status, "final_department_id": final_dept_id}


@router.get("/admin/suspicious-complaints")
def list_suspicious_complaints(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Complaint).where(
            (Complaint.is_flagged_suspicious == True)
            | (Complaint.verification_status.in_(["REJECTED", "CONTRADICTED", "MANUAL_REVIEW", "NOT_RESOLVED"]))
        )
    ).scalars().all()
    cit_ids = list({c.citizen_id for c in rows})
    cits = {u.id: u for u in db.execute(select(User).where(User.id.in_(cit_ids))).scalars().all()} if cit_ids else {}
    return [
        {
            "id": c.id,
            "ticket_number": c.ticket_number,
            "title": c.title,
            "category": c.category,
            "status": c.status,
            "verification_status": c.verification_status,
            "verification_notes": c.verification_notes,
            "image_phash": c.image_phash,
            "exif_lat": c.exif_lat,
            "exif_lon": c.exif_lon,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "media_urls": c.media_urls_json,
            "citizen_id": c.citizen_id,
            "citizen_name": cits[c.citizen_id].full_name if c.citizen_id in cits else "Citizen",
            "citizen_plagiarism_strikes": cits[c.citizen_id].plagiarism_strikes if c.citizen_id in cits else 0,
            "citizen_focus_priority_score": cits[c.citizen_id].focus_priority_score if c.citizen_id in cits else 1.0,
            "is_marked_fake_plagiarism": c.is_marked_fake_plagiarism,
            "priority_weight": c.priority_weight,
            "policy_note": "Human review required — citizens receive a plagiarism strike only after administrator confirmation.",
        }
        for c in rows
    ]


@router.post("/admin/complaints/{complaint_id}/review")
def review_suspicious_complaint(
    complaint_id: int,
    verdict: str = Query(..., pattern="^(ELIGIBLE_FOR_VERIFICATION|MANUAL_REVIEW|NOT_RESOLVED|REJECTED|FAKE_PLAGIARISM|VERIFIED|UNVERIFIED|CONTRADICTED)$"),
    note: str = Query(default="Reviewed by Admin Officer"),
    mark_fake: bool = Query(default=False),
    request: Request = None,
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found")
    is_fake_plagiarism = verdict == "FAKE_PLAGIARISM" or (verdict == "REJECTED" and mark_fake)
    normalized = {
        "VERIFIED": "ELIGIBLE_FOR_VERIFICATION",
        "UNVERIFIED": "MANUAL_REVIEW",
        "CONTRADICTED": "REJECTED",
        "FAKE_PLAGIARISM": "REJECTED",
    }.get(verdict, verdict)
    c.verification_status = normalized
    c.verification_notes = note
    c.is_flagged_suspicious = normalized in ("REJECTED", "NOT_RESOLVED")

    cit_strikes = None
    cit_focus = None
    if is_fake_plagiarism:
        now = datetime.now(timezone.utc)
        c.status = "CLOSED_REJECTED"
        c.priority_weight = 0.0
        cit = db.get(User, c.citizen_id)
        if not c.is_marked_fake_plagiarism:
            c.is_marked_fake_plagiarism = True
            if cit:
                cit.plagiarism_strikes = int(cit.plagiarism_strikes or 0) + 1
                cit.focus_priority_score = max(0.20, round(1.0 - 0.35 * cit.plagiarism_strikes, 2))
                cit.last_plagiarism_at = now
                cit.plagiarism_note = f"{c.ticket_number}: {note}"
                db.add(Notification(
                    user_id=cit.id,
                    complaint_id=c.id,
                    notification_type="PLAGIARISM_WARNING",
                    title=f"Fake / Plagiarism Strike Recorded: {c.ticket_number}",
                    title_ta=f"போலி புகார் எச்சரிக்கை: {c.ticket_number}",
                    message=f"Strike #{cit.plagiarism_strikes}: Future complaints will be triaged with reduced focus priority ({cit.focus_priority_score:.0%}). Reason: {note}",
                    message_ta=f"எச்சரிக்கை #{cit.plagiarism_strikes}: வருங்கால புகார்களுக்கு முன்னுரிமை குறைக்கப்படும் ({cit.focus_priority_score:.0%}).",
                ))
        if cit:
            cit_strikes = cit.plagiarism_strikes
            cit_focus = cit.focus_priority_score

    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_role=admin.role,
        action="ADMIN_FAKE_PLAGIARISM_STRIKE" if is_fake_plagiarism else "ADMIN_HUMAN_VERIFICATION_REVIEW",
        entity_type="COMPLAINT",
        entity_id=c.ticket_number,
        details_json={"verdict": verdict, "note": note, "is_fake_plagiarism": is_fake_plagiarism},
        ip_address=request.client.host if request and request.client else None,
    ))
    db.commit()
    return {
        "ticket_number": c.ticket_number,
        "verification_status": c.verification_status,
        "status": c.status,
        "is_marked_fake_plagiarism": c.is_marked_fake_plagiarism,
        "citizen_plagiarism_strikes": cit_strikes,
        "citizen_focus_priority_score": cit_focus,
    }


@router.post("/admin/clusters/run")
def trigger_clustering(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    clusters = run_complaint_clustering(db)
    return {"clusters_generated": len(clusters), "clusters": clusters}


@router.get("/admin/clusters")
def get_clusters(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    clusters = db.execute(select(ComplaintCluster).order_by(ComplaintCluster.impact_per_rupee.desc())).scalars().all()
    if not clusters:
        return run_complaint_clustering(db)
    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    return [
        {
            "id": cl.id,
            "cluster_code": cl.cluster_code,
            "title": cl.title,
            "title_ta": cl.title_ta,
            "category": cl.category,
            "ward_id": cl.ward_id,
            "ward_number": wards[cl.ward_id].ward_number if cl.ward_id in wards else None,
            "zone_name": wards[cl.ward_id].zone_name if cl.ward_id in wards else None,
            "centroid_lat": cl.centroid_lat,
            "centroid_lon": cl.centroid_lon,
            "complaint_count": cl.complaint_count,
            "probable_cause": cl.probable_cause,
            "cause_confidence": cl.cause_confidence,
            "algorithm": cl.algorithm,
            "estimated_cost_inr": cl.estimated_cost_inr,
            "cost_source_type": cl.cost_source_type,
            "impact_score": cl.impact_score,
            "impact_per_rupee": cl.impact_per_rupee,
            "is_synthetic": cl.is_synthetic,
        }
        for cl in clusters
    ]


@router.get("/admin/cost-tables")
def get_cost_tables(db: Session = Depends(get_db)):
    rows = db.execute(select(CostTable).order_by(CostTable.id)).scalars().all()
    return [
        {
            "id": r.id,
            "work_code": r.work_code,
            "category": r.category,
            "description": r.description,
            "unit": r.unit,
            "base_unit_cost_inr": r.base_unit_cost_inr,
            "coimbatore_uplift_pct": r.coimbatore_uplift_pct,
            "gst_overheads_pct": r.gst_overheads_pct,
            "effective_unit_cost_inr": r.effective_unit_cost_inr,
            "typical_cluster_units": r.typical_cluster_units,
            "cost_source_type": r.cost_source_type,
            "source_reference": r.source_reference,
        }
        for r in rows
    ]


@router.post("/admin/budget/simulate")
def budget_simulator(
    body: BudgetSimIn,
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    return simulate_budget_priority(
        db,
        total_budget_inr=body.total_budget_inr,
        prioritize_by=body.prioritize_by,
        zone_filter=body.zone_filter,
    )


@router.get("/admin/predictive-analysis")
def predictive_analysis(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    return compute_predictive_risk(db)


@router.get("/admin/fraud-equity-audit")
def fraud_and_equity_audit(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    return compute_fraud_and_equity_audit(db)


@router.get("/admin/export/complaints.csv")
def export_complaints_csv(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(Complaint).order_by(Complaint.id)).scalars().all()
    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "ticket_number", "category", "title", "severity", "status",
        "ward_number", "zone_name", "department", "latitude", "longitude",
        "verification_status", "ping_pong_count", "is_synthetic", "data_origin", "created_at",
    ])
    for c in rows:
        w = wards.get(c.ward_id)
        d = depts.get(c.primary_department_id)
        writer.writerow([
            c.ticket_number, c.category, c.title, c.severity, c.status,
            w.ward_number if w else "", w.zone_name if w else "", d.name if d else "",
            c.latitude, c.longitude, c.verification_status, c.ping_pong_count,
            c.is_synthetic, c.data_origin, c.created_at.isoformat(),
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=makkalvoice_coimbatore_complaints.csv"},
    )


@router.get("/admin/audit-logs")
def get_audit_logs(
    limit: int = Query(default=100, le=300),
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).scalars().all()
    return [
        {
            "id": a.id,
            "actor_user_id": a.actor_user_id,
            "actor_role": a.actor_role,
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "details": a.details_json,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/admin/workers")
def list_workers(
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(User).where(User.role == "WORKER").order_by(User.id)).scalars().all()
    depts = {d.id: d.name for d in db.execute(select(Department)).scalars().all()}
    return [
        {
            "id": u.id,
            "full_name": u.full_name,
            "worker_code": u.worker_code,
            "department_id": u.department_id,
            "department_name": depts.get(u.department_id, ""),
            "ward_id": u.ward_id,
            "phone": u.phone,
            "is_active": u.is_active,
            "is_synthetic": u.is_synthetic,
        }
        for u in rows
    ]


@router.post("/admin/workers", status_code=201)
def create_worker(
    body: WorkerCreateIn,
    request: Request,
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    if db.execute(select(User).where(User.worker_code == body.worker_code.strip())).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Worker code already exists")
    u = User(
        role="WORKER",
        full_name=body.full_name.strip(),
        worker_code=body.worker_code.strip(),
        phone=body.phone,
        password_hash=hash_password(body.password),
        preferred_lang=body.preferred_lang,
        department_id=body.department_id,
        ward_id=body.ward_id,
        is_synthetic=False,
    )
    db.add(u)
    db.add(AuditLog(
        actor_user_id=admin.id,
        actor_role=admin.role,
        action="WORKER_CREATED",
        entity_type="USER",
        entity_id=body.worker_code.strip(),
        details_json={"department_id": body.department_id},
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    db.refresh(u)
    return {"id": u.id, "worker_code": u.worker_code, "full_name": u.full_name}


@router.patch("/admin/wards/{ward_id}")
def update_ward(
    ward_id: int,
    body: WardCreateUpdateIn,
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    w = db.get(Ward, ward_id)
    if not w:
        raise HTTPException(status_code=404, detail="Ward not found")
    if body.ward_name:
        w.ward_name = body.ward_name
    if body.ward_name_ta:
        w.ward_name_ta = body.ward_name_ta
    if body.zone_name:
        w.zone_name = body.zone_name
    db.commit()
    return {"id": w.id, "ward_number": w.ward_number, "ward_name": w.ward_name, "zone_name": w.zone_name}


@router.patch("/admin/departments/{dept_id}")
def update_department(
    dept_id: int,
    body: DepartmentCreateUpdateIn,
    admin: User = Depends(require_roles("ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    d = db.get(Department, dept_id)
    if not d:
        raise HTTPException(status_code=404, detail="Department not found")
    if body.name:
        d.name = body.name
    if body.name_ta:
        d.name_ta = body.name_ta
    if body.sla_hours:
        d.sla_hours = body.sla_hours
    if body.parent_agency:
        d.parent_agency = body.parent_agency
    db.commit()
    return {"id": d.id, "code": d.code, "name": d.name, "sla_hours": d.sla_hours}


@router.get("/worker/performance")
def worker_performance(
    worker: User = Depends(require_roles("WORKER", "ADMIN_OFFICER")),
    db: Session = Depends(get_db),
):
    assigns = db.execute(
        select(ComplaintAssignment).where(ComplaintAssignment.assigned_worker_id == worker.id)
    ).scalars().all()
    if not assigns and worker.department_id:
        assigns = db.execute(
            select(ComplaintAssignment).where(ComplaintAssignment.department_id == worker.department_id)
        ).scalars().all()
    completed = [a for a in assigns if a.status == "COMPLETED"]
    rejected = [a for a in assigns if a.status in ("REJECTED", "TRANSFERRED")]
    return {
        "worker_code": worker.worker_code,
        "full_name": worker.full_name,
        "total_assigned": len(assigns),
        "completed": len(completed),
        "pending_or_active": len([a for a in assigns if a.status in ("PENDING", "ACCEPTED", "IN_PROGRESS")]),
        "transferred_or_rejected": len(rejected),
        "completion_rate_pct": round(100.0 * len(completed) / len(assigns), 1) if assigns else 0.0,
    }


@router.get("/notifications")
def list_notifications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50)
    ).scalars().all()
    return [
        {
            "id": n.id,
            "complaint_id": n.complaint_id,
            "notification_type": n.notification_type,
            "title": n.title,
            "title_ta": n.title_ta,
            "message": n.message,
            "message_ta": n.message_ta,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.patch("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.get(Notification, notif_id)
    if not n or n.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}
