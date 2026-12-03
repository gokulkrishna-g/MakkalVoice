"""Ownership Intelligence, NetworkX Infrastructure Graph, and AI Dispute Resolver."""
from __future__ import annotations

import math
from typing import Any
import networkx as nx
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.models import (
    AssetRelationship,
    Complaint,
    ComplaintTransfer,
    Department,
    InfrastructureAsset,
    Ward,
)

# Bilingual (English + Tamil) civic issue keywords -> candidate department codes & weights
KEYWORD_DEPT_RULES: list[tuple[str, list[str], float, str]] = [
    ("CCMC_ROADS", ["pothole", "road", "tar", "bitumen", "asphalt", "crater", "pavement", "footpath", "சாலை", "குழி", "தார்"], 0.42, "Road surface / pothole terminology"),
    ("CCMC_SWD", ["drain", "stormwater", "waterlogging", "flood", "culvert", "silt", "overflow", "வடிகால்", "மழைநீர்", "நீர் தேக்கம்"], 0.45, "Stormwater drain / waterlogging terminology"),
    ("CCMC_WATER", ["water", "pipe", "leak", "tap", "drinking", "valve", "pressure", "turbid", "குடிநீர்", "குழாய்", "கசிவு"], 0.45, "Drinking water pipeline / supply terminology"),
    ("CCMC_SWM", ["garbage", "waste", "trash", "bin", "dump", "plastic", "clean", "sweep", "குப்பை", "திடக்கழிவு"], 0.46, "Solid waste / garbage terminology"),
    ("CCMC_ELEC", ["light", "street light", "streetlight", "lamp", "led", "dark", "pole", "தெருவிளக்கு", "மின்விளக்கு"], 0.46, "Street lighting terminology"),
    ("CCMC_UGD", ["sewer", "sewage", "manhole", "ugd", "drainage smell", "பாதாள சாக்கடை", "கழிவுநீர்"], 0.44, "Underground sewage / manhole terminology"),
    ("CCMC_HEALTH", ["toilet", "sanitation", "mosquito", "stagnant", "fogging", "கழிப்பறை", "சுகாதாரம்", "கொசு"], 0.42, "Public sanitation / health terminology"),
    ("TN_HIGHWAYS", ["highway", "nh", "sh", "state highway", "bypass", "flyover", "நெடுஞ்சாலை", "புறவழிச்சாலை"], 0.48, "State / National Highway corridor indicator"),
    ("TN_WRD", ["lake", "tank", "canal", "river", "bund", "noyyal", "valankulam", "singanallur tank", "குளம்", "வாய்க்கால்", "ஆறு"], 0.46, "Major waterbody / canal (WRD) indicator"),
    ("TANGEDCO", ["transformer", "feeder", "substation", "high tension", "power cut", "மின்மாற்றி", "மின்சார"], 0.46, "TANGEDCO power distribution asset"),
]


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def detect_ward_for_point(db: Session, lat: float, lon: float) -> Ward | None:
    """Use PostGIS ST_Contains first, falling back to nearest centroid inside Coimbatore."""
    sql = text(
        "SELECT id FROM wards WHERE ST_Contains(boundary, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)) LIMIT 1"
    )
    row = db.execute(sql, {"lat": lat, "lon": lon}).first()
    if row:
        return db.get(Ward, row[0])
    # Nearest ward centroid fallback if on boundary edge
    wards = db.execute(select(Ward)).scalars().all()
    if not wards:
        return None
    return min(wards, key=lambda w: _haversine_m(lat, lon, w.centroid_lat, w.centroid_lon))


def find_nearby_assets(db: Session, lat: float, lon: float, radius_m: float = 350.0, limit: int = 12) -> list[dict[str, Any]]:
    """Query PostGIS ST_DWithin on geography-cast asset geometry, returning sorted nearby assets."""
    sql = text("""
        SELECT id, asset_code, asset_type, name, highway_class, ward_id,
               owning_department_id, candidate_department_name,
               ownership_verification_status, ownership_confidence,
               centroid_lat, centroid_lon, source_dataset,
               ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography) AS dist_m
        FROM infrastructure_assets
        WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius)
        ORDER BY dist_m ASC
        LIMIT :lim
    """)
    rows = db.execute(sql, {"lat": lat, "lon": lon, "radius": radius_m, "lim": limit}).mappings().all()
    return [dict(r) for r in rows]


def build_infrastructure_graph(db: Session, ward_id: int | None = None, limit_edges: int = 180) -> dict[str, Any]:
    """Build a NetworkX graph of infrastructure assets, relationships, and department ownership."""
    g = nx.Graph()
    stmt = select(AssetRelationship)
    rels = db.execute(stmt.limit(limit_edges)).scalars().all()

    asset_ids = set()
    for r in rels:
        asset_ids.add(r.source_asset_id)
        asset_ids.add(r.target_asset_id)

    if ward_id is not None:
        ward_assets = db.execute(
            select(InfrastructureAsset).where(InfrastructureAsset.ward_id == ward_id).limit(80)
        ).scalars().all()
        for a in ward_assets:
            asset_ids.add(a.id)

    assets = []
    if asset_ids:
        assets = db.execute(
            select(InfrastructureAsset).where(InfrastructureAsset.id.in_(list(asset_ids)))
        ).scalars().all()
    else:
        assets = db.execute(select(InfrastructureAsset).limit(60)).scalars().all()

    dept_map = {d.id: d for d in db.execute(select(Department)).scalars().all()}

    nodes = []
    edges = []
    for a in assets:
        node_id = f"asset:{a.id}"
        g.add_node(node_id, kind="ASSET", label=a.name, asset_type=a.asset_type)
        nodes.append({
            "id": node_id,
            "kind": "ASSET",
            "label": a.name,
            "asset_type": a.asset_type,
            "ward_id": a.ward_id,
            "ownership_status": a.ownership_verification_status,
            "confidence": a.ownership_confidence,
            "candidate_department": a.candidate_department_name,
        })
        if a.owning_department_id and a.owning_department_id in dept_map:
            d = dept_map[a.owning_department_id]
            dnode = f"dept:{d.code}"
            if dnode not in g:
                g.add_node(dnode, kind="DEPARTMENT", label=d.name, code=d.code)
                nodes.append({
                    "id": dnode,
                    "kind": "DEPARTMENT",
                    "label": d.name,
                    "label_ta": d.name_ta,
                    "code": d.code,
                })
            g.add_edge(node_id, dnode, rel="OWNED_OR_MANAGED_BY", weight=a.ownership_confidence)
            edges.append({
                "source": node_id,
                "target": dnode,
                "relationship": f"CANDIDATE_OWNER ({a.ownership_verification_status})",
                "weight": a.ownership_confidence,
            })

    asset_id_set = {a.id for a in assets}
    for r in rels:
        if r.source_asset_id in asset_id_set and r.target_asset_id in asset_id_set:
            s_id = f"asset:{r.source_asset_id}"
            t_id = f"asset:{r.target_asset_id}"
            g.add_edge(s_id, t_id, rel=r.relationship_type, weight=r.weight)
            edges.append({
                "source": s_id,
                "target": t_id,
                "relationship": r.relationship_type,
                "weight": r.weight,
                "evidence_note": r.evidence_note,
            })

    return {
        "node_count": g.number_of_nodes(),
        "edge_count": g.number_of_edges(),
        "connected_components": nx.number_connected_components(g) if g.number_of_nodes() > 0 else 0,
        "nodes": nodes,
        "edges": edges,
        "note": "OSM-derived assets carry RULE_BASED/UNVERIFIED candidate ownership until confirmed by CCMC asset registry.",
    }


def analyze_ownership(
    db: Session,
    title: str,
    description: str,
    category: str,
    lat: float,
    lon: float,
) -> dict[str, Any]:
    """Determine candidate owning departments with confidence, graph context & reasoning."""
    depts_by_code = {d.code: d for d in db.execute(select(Department)).scalars().all()}
    depts_by_id = {d.id: d for d in depts_by_code.values()}
    nearby = find_nearby_assets(db, lat, lon, radius_m=400.0, limit=10)

    scores: dict[str, float] = {code: 0.05 for code in depts_by_code}
    reasons: dict[str, list[str]] = {code: [] for code in depts_by_code}

    # 1. Text & category rules (English + Tamil)
    text_blob = f"{category} {title} {description}".lower()
    for dcode, kws, wt, label in KEYWORD_DEPT_RULES:
        if dcode not in scores:
            continue
        hits = [kw for kw in kws if kw in text_blob]
        if hits:
            scores[dcode] += wt
            reasons[dcode].append(f"{label} (matched: {', '.join(hits[:3])})")

    # 2. Spatial asset proximity evidence
    for asset in nearby:
        d_id = asset.get("owning_department_id")
        if d_id and d_id in depts_by_id:
            dcode = depts_by_id[d_id].code
            dist = float(asset.get("dist_m") or 200.0)
            prox_boost = max(0.08, 0.35 * (1.0 - min(dist, 400.0) / 400.0)) * float(asset.get("ownership_confidence") or 0.7)
            scores[dcode] += prox_boost
            reasons[dcode].append(
                f"Nearby {asset['asset_type']} '{asset['name']}' at {dist:.0f}m "
                f"[{asset['ownership_verification_status']}]"
            )

    # 3. Historical resolution/transfer prior
    past_resolved = db.execute(
        select(Complaint.primary_department_id)
        .where(Complaint.category == category, Complaint.status == "VERIFIED_CLOSED")
        .limit(25)
    ).scalars().all()
    for pdid in past_resolved:
        if pdid in depts_by_id:
            dc = depts_by_id[pdid].code
            scores[dc] += 0.02

    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    total_s = sum(max(0.0, s) for _, s in ranked[:4]) or 1.0
    candidates = []
    for code, raw_s in ranked[:4]:
        dept = depts_by_code[code]
        conf = round(min(0.95, max(0.15, raw_s / total_s)), 2)
        candidates.append({
            "department_id": dept.id,
            "department_code": dept.code,
            "department_name": dept.name,
            "department_name_ta": dept.name_ta,
            "sla_hours": dept.sla_hours,
            "confidence": conf,
            "reasons": reasons[code] or ["Default municipal fallback prior"],
        })

    lead = candidates[0]
    multi_dept_suggested = len(candidates) > 1 and candidates[1]["confidence"] >= 0.25
    return {
        "recommended_department": lead,
        "candidates": candidates,
        "multi_department_suggested": multi_dept_suggested,
        "supporting_department": candidates[1] if multi_dept_suggested else None,
        "nearby_assets": [
            {
                "asset_code": a["asset_code"],
                "name": a["name"],
                "asset_type": a["asset_type"],
                "distance_m": round(float(a["dist_m"]), 1),
                "candidate_department": a["candidate_department_name"],
                "verification_status": a["ownership_verification_status"],
            }
            for a in nearby[:6]
        ],
        "reasoning_summary": "; ".join(lead["reasons"]),
    }
