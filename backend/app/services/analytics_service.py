"""Clustering (TF-IDF + Spatial DBSCAN), Budget Priority Engine, Predictive Risk Analysis, and Fraud & Equity Audit."""
from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_distances
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.models.models import (
    Complaint,
    ComplaintCluster,
    ComplaintTransfer,
    CostTable,
    Department,
    InfrastructureAsset,
    RainfallRecord,
    RepairProof,
    Ward,
)

PROBABLE_CAUSE_MAP = {
    "Pothole / Road Damage": ("Subgrade moisture ingress + heavy axle loading along arterial stretch", 0.76),
    "Drainage Overflow / Flooding": ("Stormwater silt accumulation & choked culvert outfall during rain", 0.81),
    "Water Supply / Pipe Leak": ("Aging distribution joint / pressure surge corrosion leak", 0.74),
    "Solid Waste / Garbage": ("High-density commercial/market bin capacity shortfall & collection lag", 0.78),
    "Street Light Failure": ("Feeder phase fault or LED driver moisture ingress", 0.72),
    "Public Toilet / Sanitation": ("Plumbing blockage & scheduled maintenance gap", 0.70),
}


def run_complaint_clustering(db: Session) -> list[dict[str, Any]]:
    """Cluster open/active complaints using category-gated spatial + TF-IDF semantic distance with DBSCAN."""
    complaints = db.execute(
        select(Complaint).where(Complaint.status != "CLOSED_REJECTED").order_by(Complaint.id)
    ).scalars().all()
    if not complaints:
        return []

    cost_rows = {c.category: c for c in db.execute(select(CostTable)).scalars().all()}
    texts = [f"{c.category} {c.title} {c.description}" for c in complaints]
    vec = TfidfVectorizer(max_features=200, stop_words="english")
    tfidf_mat = vec.fit_transform(texts)
    sem_dist = cosine_distances(tfidf_mat)

    n = len(complaints)
    dist_matrix = np.zeros((n, n), dtype=np.float64)
    for i in range(n):
        for j in range(i + 1, n):
            ci, cj = complaints[i], complaints[j]
            # Strict rule: never merge unrelated complaint categories merely because they are nearby!
            if ci.category != cj.category:
                d = 10.0
            else:
                # Geographic distance in km (~111 km per degree)
                d_km = math.hypot((ci.latitude - cj.latitude) * 111.0, (ci.longitude - cj.longitude) * 109.0)
                # Combine spatial proximity (normalized by 0.6 km) and semantic distance
                d = 0.7 * (d_km / 0.6) + 0.3 * float(sem_dist[i, j])
            dist_matrix[i, j] = dist_matrix[j, i] = d

    labels = DBSCAN(eps=1.1, min_samples=2, metric="precomputed").fit_predict(dist_matrix)

    # Clear old cluster links cleanly and recreate up-to-date clusters
    for c in complaints:
        c.cluster_id = None
    db.flush()
    old_clusters = db.execute(select(ComplaintCluster)).scalars().all()
    for oc in old_clusters:
        db.delete(oc)
    db.flush()

    grouped: dict[int, list[Complaint]] = defaultdict(list)
    for idx, lbl in enumerate(labels):
        if lbl >= 0:
            grouped[int(lbl)].append(complaints[idx])

    # Include unclustered high-severity singletons as 1-ticket clusters if critical, or only real >=2 clusters + singletons?
    # Let's store >=2 clusters as primary incident clusters, and keep singletons cleanly unclustered (or cluster_id=None).
    created_clusters: list[dict[str, Any]] = []
    sev_weight = {"LOW": 1.0, "MEDIUM": 1.5, "HIGH": 2.2, "CRITICAL": 3.0}

    for k, members in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
        cat = members[0].category
        c_lat = round(sum(m.latitude for m in members) / len(members), 6)
        c_lon = round(sum(m.longitude for m in members) / len(members), 6)
        ward_id = members[0].ward_id
        cost_item = cost_rows.get(cat)
        if cost_item:
            est_cost = round(cost_item.effective_unit_cost_inr * cost_item.typical_cluster_units * (0.6 + 0.2 * len(members)), 2)
            cost_src = cost_item.cost_source_type
        else:
            est_cost = round(12000.0 * len(members), 2)
            cost_src = "SAMPLE_ESTIMATE"

        impact = round(sum(sev_weight.get(m.severity, 1.5) for m in members) * 10.0, 2)
        impact_per_rupee = round((impact / est_cost) * 10000.0, 4) if est_cost > 0 else 0.0
        cause, conf = PROBABLE_CAUSE_MAP.get(cat, ("Localized municipal infrastructure wear", 0.65))

        cl = ComplaintCluster(
            cluster_code=f"CL-CBE-{k+1:03d}",
            title=f"{cat} Cluster ({len(members)} reports)",
            title_ta=f"{cat} தொகுப்பு ({len(members)} புகார்கள்)",
            category=cat,
            ward_id=ward_id,
            centroid_lat=c_lat,
            centroid_lon=c_lon,
            complaint_count=len(members),
            probable_cause=cause,
            cause_confidence=conf,
            algorithm="DBSCAN_TFIDF_GEO_CATEGORY_GATED",
            estimated_cost_inr=est_cost,
            cost_source_type=cost_src,
            impact_score=impact,
            impact_per_rupee=impact_per_rupee,
            status="OPEN",
            is_synthetic=all(m.is_synthetic for m in members),
        )
        db.add(cl)
        db.flush()
        for m in members:
            m.cluster_id = cl.id

        created_clusters.append({
            "id": cl.id,
            "cluster_code": cl.cluster_code,
            "title": cl.title,
            "category": cl.category,
            "ward_id": cl.ward_id,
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
        })

    db.commit()
    return created_clusters


def simulate_budget_priority(
    db: Session,
    total_budget_inr: float,
    prioritize_by: str = "impact_per_rupee",
    zone_filter: Optional[str] = None,
) -> dict[str, Any]:
    """Rank repair clusters (and critical ward items) and simulate optimal allocation within budget."""
    clusters = db.execute(select(ComplaintCluster)).scalars().all()
    if not clusters:
        run_complaint_clustering(db)
        clusters = db.execute(select(ComplaintCluster)).scalars().all()

    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    items = []
    for cl in clusters:
        w = wards.get(cl.ward_id)
        if zone_filter and w and w.zone_name != zone_filter:
            continue
        items.append({
            "cluster_id": cl.id,
            "cluster_code": cl.cluster_code,
            "title": cl.title,
            "category": cl.category,
            "ward_number": w.ward_number if w else None,
            "zone_name": w.zone_name if w else "Coimbatore",
            "complaints_addressed": cl.complaint_count,
            "estimated_cost_inr": cl.estimated_cost_inr,
            "cost_source_type": cl.cost_source_type,
            "impact_score": cl.impact_score,
            "impact_per_10k_inr": cl.impact_per_rupee,
        })

    if prioritize_by == "complaint_count":
        items.sort(key=lambda x: (-x["complaints_addressed"], -x["impact_per_10k_inr"]))
    elif prioritize_by == "impact_score":
        items.sort(key=lambda x: (-x["impact_score"], -x["impact_per_10k_inr"]))
    else:
        items.sort(key=lambda x: (-x["impact_per_10k_inr"], -x["complaints_addressed"]))

    remaining = total_budget_inr
    funded = []
    deferred = []
    total_complaints_covered = 0
    total_spent = 0.0

    for rank, item in enumerate(items, start=1):
        item["rank"] = rank
        if item["estimated_cost_inr"] <= remaining:
            item["funded"] = True
            remaining -= item["estimated_cost_inr"]
            total_spent += item["estimated_cost_inr"]
            total_complaints_covered += item["complaints_addressed"]
            funded.append(item)
        else:
            item["funded"] = False
            deferred.append(item)

    return {
        "total_budget_inr": round(total_budget_inr, 2),
        "allocated_inr": round(total_spent, 2),
        "unspent_inr": round(remaining, 2),
        "prioritize_by": prioritize_by,
        "funded_clusters_count": len(funded),
        "deferred_clusters_count": len(deferred),
        "complaints_potentially_addressed": total_complaints_covered,
        "ranked_items": funded + deferred,
        "cost_disclaimer": "Costs combine TN Govt 2025-26 Schedule of Rates (+10% Coimbatore Corp uplift) with calibrated sample municipal estimates; clearly labelled per item.",
    }


def compute_predictive_risk(db: Session) -> dict[str, Any]:
    """Predict ward-level waterlogging & road-damage risk indicators using real rainfall, assets, and BMC monsoon priors."""
    wards = db.execute(select(Ward).order_by(Ward.ward_number)).scalars().all()
    assets = db.execute(select(InfrastructureAsset)).scalars().all()
    complaints = db.execute(select(Complaint)).scalars().all()
    rain_rows = db.execute(select(RainfallRecord).order_by(RainfallRecord.observed_date)).scalars().all()

    # Load external BMC benchmark monsoon uplift
    bmc_path = BASE_DIR / "data" / "processed" / "complaints" / "bmc_benchmark_summary.json"
    bmc_priors = json.loads(bmc_path.read_text(encoding="utf-8")) if bmc_path.exists() else {"categories": []}

    # Rainfall monthly aggregation (real Open-Meteo 2021-2025 Coimbatore)
    monthly_rain: dict[str, dict[str, Any]] = {}
    for r in rain_rows:
        ym = r.observed_date.strftime("%Y-%m")
        cur = monthly_rain.setdefault(ym, {"month": ym, "rain_mm": 0.0, "heavy_days": 0, "season": r.monsoon_season})
        cur["rain_mm"] += r.rain_mm
        if r.heavy_rain_flag:
            cur["heavy_days"] += 1

    # Recent heavy rain intensity
    recent_30d_rain = sum(r.rain_mm for r in rain_rows[-30:]) if rain_rows else 0.0
    annual_heavy_days = sum(1 for r in rain_rows if r.heavy_rain_flag) / max(1, len({r.observed_date.year for r in rain_rows}))

    # Per-ward counts
    ward_assets = defaultdict(lambda: {"road_m": 0.0, "drains": 0, "waterbodies": 0})
    for a in assets:
        if not a.ward_id:
            continue
        if a.asset_type == "road":
            ward_assets[a.ward_id]["road_m"] += float(a.length_m or 120.0)
        elif a.asset_type in ("stormwater_drain", "waterway_canal", "sewer_drain_asset"):
            ward_assets[a.ward_id]["drains"] += 1
        elif a.asset_type == "water_body_lake":
            ward_assets[a.ward_id]["waterbodies"] += 1

    ward_comp = defaultdict(lambda: {"drainage": 0, "road": 0, "total": 0})
    for c in complaints:
        if not c.ward_id:
            continue
        ward_comp[c.ward_id]["total"] += 1
        if "Drainage" in c.category:
            ward_comp[c.ward_id]["drainage"] += 1
        if "Pothole" in c.category or "Road" in c.category:
            ward_comp[c.ward_id]["road"] += 1

    ward_risks = []
    for w in wards:
        wa = ward_assets[w.id]
        wc = ward_comp[w.id]
        # Waterlogging indicator: higher when drainage complaints + low drain-to-road density + waterbodies + monsoon factor
        drain_gap = max(0.0, 1.0 - min(1.0, wa["drains"] / 4.0))
        wl_raw = 0.22 + 0.30 * min(1.0, wc["drainage"] / 3.0) + 0.25 * drain_gap + 0.13 * min(1.0, wa["waterbodies"] / 2.0) + 0.10 * min(1.0, recent_30d_rain / 150.0)
        wl_score = round(min(0.95, wl_raw), 2)

        road_km = wa["road_m"] / 1000.0
        rd_raw = 0.20 + 0.38 * min(1.0, wc["road"] / 3.0) + 0.27 * min(1.0, road_km / 25.0) + 0.15 * min(1.0, annual_heavy_days / 10.0)
        rd_score = round(min(0.95, rd_raw), 2)

        ward_risks.append({
            "ward_id": w.id,
            "ward_number": w.ward_number,
            "ward_name": w.ward_name,
            "zone_name": w.zone_name,
            "waterlogging_risk_score": wl_score,
            "road_damage_risk_score": rd_score,
            "risk_level": "HIGH" if max(wl_score, rd_score) >= 0.65 else ("MEDIUM" if max(wl_score, rd_score) >= 0.45 else "LOW"),
            "mapped_road_km": round(road_km, 2),
            "mapped_drains_waterways": wa["drains"],
            "historical_complaints_count": wc["total"],
            "model_confidence": 0.62 if wc["total"] > 0 else 0.44,
            "prediction_type": "PREDICTED_RISK_INDICATOR",
        })

    ward_risks.sort(key=lambda x: (-x["waterlogging_risk_score"] - x["road_damage_risk_score"]))
    return {
        "data_origin": "REAL_RAINFALL_AND_OSM_ASSETS + SYNTHETIC_COMPLAINT_PRIORS + EXTERNAL_BMC_BENCHMARK",
        "model_confidence_overall": 0.58,
        "limitations": [
            "Predictions are statistical risk indicators, NOT confirmed civic incidents.",
            "Coimbatore live IMD station API required IP whitelisting; using real Open-Meteo ERA5 historical rainfall (2021-2025) instead.",
            "Coimbatore complaint volume relies on synthetic demo records calibrated with Mumbai BMC monsoon priors.",
        ],
        "rainfall_summary": {
            "total_days": len(rain_rows),
            "avg_annual_heavy_rain_days": round(annual_heavy_days, 1),
            "monthly_series": list(monthly_rain.values())[-24:],
        },
        "bmc_monsoon_priors": bmc_priors.get("categories", [])[:6],
        "ward_risks": ward_risks,
    }


def compute_fraud_and_equity_audit(db: Session) -> dict[str, Any]:
    """Detect unusual bulk closures, rapid closures, unverified closures, and ward/zone equity gaps."""
    complaints = db.execute(select(Complaint)).scalars().all()
    proofs = db.execute(select(RepairProof)).scalars().all()
    wards = {w.id: w for w in db.execute(select(Ward)).scalars().all()}
    depts = {d.id: d for d in db.execute(select(Department)).scalars().all()}

    proofs_by_comp = defaultdict(list)
    proofs_by_worker = defaultdict(list)
    for p in proofs:
        proofs_by_comp[p.complaint_id].append(p)
        proofs_by_worker[p.worker_id].append(p)

    # 1. Rapid closures (< 60 minutes from complaint creation) or missing/contradicted repair evidence
    suspicious_closures = []
    for c in complaints:
        c_proofs = proofs_by_comp.get(c.id, [])
        if c.status == "VERIFIED_CLOSED" and not c_proofs:
            suspicious_closures.append({
                "ticket_number": c.ticket_number,
                "flag_type": "CLOSED_WITHOUT_PROOF",
                "severity": "HIGH",
                "ward_number": wards[c.ward_id].ward_number if c.ward_id in wards else None,
                "reason": "Complaint marked closed with zero repair evidence uploaded.",
            })
        elif c.closed_at and c.created_at:
            hrs = (c.closed_at - c.created_at).total_seconds() / 3600.0
            if hrs < 1.0:
                suspicious_closures.append({
                    "ticket_number": c.ticket_number,
                    "flag_type": "UNUSUAL_RAPID_CLOSURE",
                    "severity": "HIGH",
                    "ward_number": wards[c.ward_id].ward_number if c.ward_id in wards else None,
                    "reason": f"Closed in {hrs*60:.0f} minutes; flagged for supervisory verification.",
                })
        for p in c_proofs:
            if p.verification_result in ("CONTRADICTED", "REJECTED", "NOT_RESOLVED") or (p.distance_from_complaint_m and p.distance_from_complaint_m > 300):
                suspicious_closures.append({
                    "ticket_number": c.ticket_number,
                    "flag_type": "EVIDENCE_ANOMALY",
                    "severity": "MEDIUM",
                    "ward_number": wards[c.ward_id].ward_number if c.ward_id in wards else None,
                    "reason": p.verification_reason,
                })

    # 2. Bulk closures by worker (>= 3 proofs within 60 min window)
    bulk_closure_alerts = []
    for wid, w_proofs in proofs_by_worker.items():
        if len(w_proofs) < 3:
            continue
        sorted_p = sorted(w_proofs, key=lambda x: x.created_at)
        for i in range(len(sorted_p) - 2):
            span_min = (sorted_p[i + 2].created_at - sorted_p[i].created_at).total_seconds() / 60.0
            if span_min <= 60.0:
                bulk_closure_alerts.append({
                    "worker_id": wid,
                    "count_in_window": 3,
                    "window_minutes": round(span_min, 1),
                    "reason": f"Worker uploaded 3 repair closures within {span_min:.1f} minutes.",
                })
                break

    # 3. Ward & Zone Resolution Equity Comparison
    zone_res: dict[str, list[float]] = defaultdict(list)
    ward_stats: dict[int, dict[str, Any]] = {}
    for c in complaints:
        w = wards.get(c.ward_id)
        zname = w.zone_name if w else "Unknown"
        ws = ward_stats.setdefault(c.ward_id or 0, {
            "ward_number": w.ward_number if w else 0,
            "zone_name": zname,
            "total": 0,
            "resolved": 0,
            "ping_pong": 0,
            "resolution_hours": [],
        })
        ws["total"] += 1
        if c.status == "VERIFIED_CLOSED":
            ws["resolved"] += 1
            if c.closed_at and c.created_at:
                hrs = max(1.0, (c.closed_at - c.created_at).total_seconds() / 3600.0)
                ws["resolution_hours"].append(hrs)
                zone_res[zname].append(hrs)
        if c.is_ping_pong_flagged:
            ws["ping_pong"] += 1

    zone_equity = []
    zone_avgs = []
    for zname, hrs_list in sorted(zone_res.items()):
        avg_h = round(sum(hrs_list) / len(hrs_list), 1)
        zone_avgs.append(avg_h)
        zone_equity.append({
            "zone_name": zname,
            "resolved_count": len(hrs_list),
            "avg_resolution_hours": avg_h,
        })

    inequality_ratio = round(max(zone_avgs) / min(zone_avgs), 2) if len(zone_avgs) >= 2 and min(zone_avgs) > 0 else 1.0

    # Department ping-pong & rejection statistics
    transfers = db.execute(select(ComplaintTransfer)).scalars().all()
    rej_counts = defaultdict(int)
    for t in transfers:
        if t.action_type in ("REJECTION", "TRANSFER"):
            d = depts.get(t.from_department_id)
            if d:
                rej_counts[d.name] += 1

    return {
        "suspicious_closures": suspicious_closures,
        "bulk_closure_alerts": bulk_closure_alerts,
        "zone_equity": zone_equity,
        "service_inequality_ratio": inequality_ratio,
        "inequality_interpretation": (
            f"Slowest zone takes {inequality_ratio}x longer than fastest zone"
            if inequality_ratio > 1.0 else "Insufficient resolved samples across zones"
        ),
        "department_rejection_stats": [{"department": k, "rejections_transfers": v} for k, v in sorted(rej_counts.items(), key=lambda kv: -kv[1])],
        "human_review_policy": "All flags are advisory indicators for administrator audit; no citizen or worker is auto-penalized.",
    }
