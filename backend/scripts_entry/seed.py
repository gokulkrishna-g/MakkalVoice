"""Idempotent database seeder for MakkalVoice (Coimbatore Pilot).

Loads:
- Real CCMC 100-ward boundaries & centroids (data/processed/wards/coimbatore_wards.geojson)
- Real TN / CCMC civic departments (aligned with Layer List.xlsx & MAWS Policy Note 2025-26)
- Real Coimbatore OSM infrastructure assets & major/arterial roads + AssetRelationship graph edges
- Real Coimbatore 2021-2025 historical rainfall records (Open-Meteo ERA5)
- Official TN PWD 2025-26 Schedule of Rates cost catalog (repair_cost_catalog.csv)
- Clearly labelled SYNTHETIC_DEMO operational records (users, complaints, assignments, transfers,
  disputes, repair proofs, citizen confirmations, clusters, notifications, audit logs), also
  exported to data/synthetic/*.json for full transparency.
"""
from __future__ import annotations

import json
import math
import random
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd
from geoalchemy2.shape import from_shape
from PIL import Image, ImageDraw
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import unary_union
from sqlalchemy import func, select, text

from app.core.config import BASE_DIR, settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.models import (
    AssetRelationship,
    AuditLog,
    CitizenConfirmation,
    Complaint,
    ComplaintAssignment,
    ComplaintCluster,
    ComplaintEvidence,
    ComplaintTransfer,
    CostTable,
    Department,
    InfrastructureAsset,
    LocalBody,
    Notification,
    OwnershipDispute,
    RainfallRecord,
    RepairProof,
    User,
    Ward,
)

PROC = BASE_DIR / "data" / "processed"
RAW = BASE_DIR / "data" / "raw"
SYNTH = BASE_DIR / "data" / "synthetic"
UPLOADS = Path(settings.UPLOAD_DIR)

ZONE_TA = {
    "Central Zone": "மத்திய மண்டலம்",
    "East Zone": "கிழக்கு மண்டலம்",
    "North Zone": "வடக்கு மண்டலம்",
    "South Zone": "தெற்கு மண்டலம்",
    "West Zone": "மேற்கு மண்டலம்",
}

DEPARTMENTS = [
    ("CCMC_ROADS", "CCMC Engineering & Roads Wing", "கோவை மாநகராட்சி சாலைகள் பிரிவு", "CCMC / MAWS", "MUNICIPAL", 72, False, "MAWS Policy Note 2025-26 & TN State GIS Layer List"),
    ("CCMC_SWD", "CCMC Stormwater Drain Wing", "கோவை மாநகராட்சி மழைநீர் வடிகால் பிரிவு", "CCMC / MAWS", "MUNICIPAL", 48, False, "CCMC Engineering / PM Gati Sakthi"),
    ("CCMC_WATER", "CCMC Water Supply & TWAD Coordination", "கோவை மாநகராட்சி குடிநீர் வழங்கல் பிரிவு", "CCMC / TWAD Board", "MUNICIPAL", 24, False, "MAWS Policy Note 2025-26 (TWAD/CCMC)"),
    ("CCMC_SWM", "CCMC Solid Waste Management (SWM)", "கோவை மாநகராட்சி திடக்கழிவு மேலாண்மை", "CCMC / MAWS", "MUNICIPAL", 24, False, "CCMC Public Health & Sanitation"),
    ("CCMC_ELEC", "CCMC Electrical & Streetlighting Wing", "கோவை மாநகராட்சி தெருவிளக்கு பிரிவு", "CCMC / MAWS", "MUNICIPAL", 48, False, "CCMC Electrical Wing"),
    ("CCMC_HEALTH", "CCMC Public Health & Sanitation", "கோவை மாநகராட்சி பொது சுகாதார பிரிவு", "CCMC / MAWS", "MUNICIPAL", 36, False, "MAWS Policy Note 2025-26"),
    ("CCMC_UGD", "CCMC Underground Drainage (UGD) Wing", "கோவை மாநகராட்சி பாதாள சாக்கடை பிரிவு", "CCMC / MAWS", "MUNICIPAL", 36, False, "TN State GIS Layer List (DMA UGD)"),
    ("TN_HIGHWAYS", "TN Highways & Minor Ports Dept", "தமிழ்நாடு நெடுஞ்சாலைத் துறை", "Govt of Tamil Nadu", "STATE_HIGHWAY", 96, True, "TN State GIS Layer List (SH/MDR/ODR)"),
    ("TN_WRD", "TN Water Resources Dept (WRD)", "தமிழ்நாடு நீர்வளத் துறை", "Govt of Tamil Nadu", "STATE_WATER_BODY", 120, True, "TN State GIS Layer List (Drainage/Waterbodies)"),
    ("TANGEDCO", "TANGEDCO (Coimbatore Electricity Circle)", "தமிழ்நாடு மின்சார வாரியம் (TANGEDCO)", "TN Energy Dept", "STATE_UTILITY", 24, True, "TN State GIS Layer List (Energy Dept)"),
]


def _to_multipolygon(geom) -> MultiPolygon:
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    return geom


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def seed_geography(db) -> tuple[LocalBody, dict[int, Ward]]:
    lb = db.execute(select(LocalBody).where(LocalBody.code == "CCMC")).scalar_one_or_none()
    wards_gdf = gpd.read_file(PROC / "wards" / "coimbatore_wards.geojson")
    if lb is None:
        city_union = _to_multipolygon(unary_union(wards_gdf.geometry.tolist()))
        lb = LocalBody(
            code="CCMC",
            name="Coimbatore City Municipal Corporation",
            name_ta="கோயம்புத்தூர் மாநகராட்சி",
            town_lgd_code=252653,
            census_code="803984",
            state_name="Tamil Nadu",
            source_dataset="CCMC Ward Boundary KML (3111f6d4-f8db-44c2-a608-61c975e9b744.kml)",
            boundary=from_shape(city_union, srid=4326),
        )
        db.add(lb)
        db.flush()

    existing_wards = {w.ward_number: w for w in db.execute(select(Ward)).scalars().all()}
    for _, row in wards_gdf.iterrows():
        wno = int(row["ward_number"])
        if wno in existing_wards:
            continue
        zname = str(row["zone_name"])
        w = Ward(
            local_body_id=lb.id,
            ward_number=wno,
            ward_name=f"Ward {wno}",
            ward_name_ta=f"வார்டு {wno}",
            ward_lgd_code=int(row["ward_lgd_code"]) if pd.notna(row["ward_lgd_code"]) else None,
            zone_name=zname,
            zone_name_ta=ZONE_TA.get(zname, zname),
            area_sq_km=float(row["area_sq_km"]),
            centroid_lat=float(row["centroid_lat"]),
            centroid_lon=float(row["centroid_lon"]),
            source_dataset=str(row["source_dataset"]),
            boundary=from_shape(_to_multipolygon(row.geometry), srid=4326),
        )
        db.add(w)
        existing_wards[wno] = w
    db.commit()
    return lb, {w.ward_number: w for w in db.execute(select(Ward)).scalars().all()}


def seed_departments(db) -> dict[str, Department]:
    existing = {d.code: d for d in db.execute(select(Department)).scalars().all()}
    for code, name, name_ta, parent, scope, sla, ext, ref in DEPARTMENTS:
        if code not in existing:
            d = Department(
                code=code,
                name=name,
                name_ta=name_ta,
                parent_agency=parent,
                jurisdiction_scope=scope,
                sla_hours=sla,
                is_external_state=ext,
                source_reference=ref,
            )
            db.add(d)
    db.commit()
    return {d.code: d for d in db.execute(select(Department)).scalars().all()}


def seed_infrastructure(db, wards: dict[int, Ward], depts: dict[str, Department]):
    existing_cnt = db.execute(select(func.count(InfrastructureAsset.id))).scalar() or 0
    if existing_cnt > 0:
        return

    dept_name_map = {
        "CCMC Engineering & Roads Wing": depts["CCMC_ROADS"].id,
        "TN Highways & Minor Ports Dept": depts["TN_HIGHWAYS"].id,
        "NHAI / TN Highways (NH Wing)": depts["TN_HIGHWAYS"].id,
        "CCMC Stormwater Drain Wing": depts["CCMC_SWD"].id,
        "TN Water Resources Dept (WRD) / CCMC": depts["TN_WRD"].id,
        "CCMC Water Supply & TWAD Board": depts["CCMC_WATER"].id,
        "CCMC Underground Drainage (UGD) Wing": depts["CCMC_UGD"].id,
        "CCMC Electrical & Streetlighting Wing": depts["CCMC_ELEC"].id,
        "CCMC Solid Waste Management (SWM)": depts["CCMC_SWM"].id,
        "CCMC Public Health & Sanitation": depts["CCMC_HEALTH"].id,
        "TANGEDCO (TN Generation & Distribution)": depts["TANGEDCO"].id,
    }

    # 1. Load all 399 civic infrastructure & waterway assets
    infra_gdf = gpd.read_file(PROC / "infrastructure" / "coimbatore_infrastructure.geojson")
    inserted_assets: list[InfrastructureAsset] = []
    for _, row in infra_gdf.iterrows():
        wno = int(row["ward_number"]) if pd.notna(row.get("ward_number")) else None
        cand_dept = str(row["candidate_department"])
        geom_c = row.geometry.centroid
        asset = InfrastructureAsset(
            asset_code=str(row["asset_code"]),
            osm_id=int(row["osm_id"]) if pd.notna(row.get("osm_id")) else None,
            osm_type=str(row.get("osm_type") or "way"),
            asset_type=str(row["asset_type"]),
            name=str(row["name"])[:250],
            highway_class=None,
            ward_id=wards[wno].id if wno and wno in wards else None,
            owning_department_id=dept_name_map.get(cand_dept),
            candidate_department_name=cand_dept,
            ownership_verification_status=str(row["ownership_verification_status"]),
            ownership_confidence=float(row["ownership_confidence"]),
            length_m=None,
            centroid_lat=float(geom_c.y),
            centroid_lon=float(geom_c.x),
            metadata_json={"source": str(row["source_dataset"])},
            source_dataset=str(row["source_dataset"]),
            geom=from_shape(row.geometry, srid=4326),
        )
        db.add(asset)
        inserted_assets.append(asset)

    # 2. Load major Coimbatore OSM roads (1,507 arterial roads) + top 1,000 named local CCMC streets
    roads_major = gpd.read_file(PROC / "roads" / "coimbatore_roads_major.geojson")
    roads_all = gpd.read_file(PROC / "roads" / "coimbatore_roads_all.geojson")
    local_named = roads_all[
        (~roads_all["osm_id"].isin(roads_major["osm_id"]))
        & (roads_all["in_ccmc_limits"] == True)
        & (~roads_all["name"].str.startswith("Unnamed"))
    ].head(1000)
    roads_combined = pd.concat([roads_major, local_named], ignore_index=True).drop_duplicates(subset=["osm_id"])

    for _, row in roads_combined.iterrows():
        wno = int(row["ward_number"]) if pd.notna(row.get("ward_number")) else None
        cand_dept = str(row["candidate_department"])
        geom_c = row.geometry.centroid
        asset = InfrastructureAsset(
            asset_code=f"OSM-ROAD-{int(row['osm_id'])}",
            osm_id=int(row["osm_id"]),
            osm_type="way",
            asset_type="road",
            name=str(row["name"])[:250],
            highway_class=str(row.get("highway_class") or ""),
            ward_id=wards[wno].id if wno and wno in wards else None,
            owning_department_id=dept_name_map.get(cand_dept),
            candidate_department_name=cand_dept,
            ownership_verification_status=str(row["ownership_verification_status"]),
            ownership_confidence=float(row["ownership_confidence"]),
            length_m=float(row["length_m"]) if pd.notna(row.get("length_m")) else None,
            centroid_lat=float(geom_c.y),
            centroid_lon=float(geom_c.x),
            metadata_json={"surface": str(row.get("surface") or ""), "ref": str(row.get("ref_code") or "")},
            source_dataset=str(row["source_dataset"]),
            geom=from_shape(row.geometry, srid=4326),
        )
        db.add(asset)
        inserted_assets.append(asset)

    db.flush()

    # 3. Build spatial AssetRelationship graph edges between nearby roads & drains/water/power assets
    non_road = [a for a in inserted_assets if a.asset_type != "road" and a.ward_id is not None]
    roads_by_ward: dict[int, list[InfrastructureAsset]] = {}
    for a in inserted_assets:
        if a.asset_type == "road" and a.ward_id is not None:
            roads_by_ward.setdefault(a.ward_id, []).append(a)

    rel_count = 0
    for asset in non_road:
        candidates = roads_by_ward.get(asset.ward_id, [])
        nearest = None
        best_d = 450.0
        for rd in candidates[:60]:
            d = _haversine_m(asset.centroid_lat, asset.centroid_lon, rd.centroid_lat, rd.centroid_lon)
            if d < best_d:
                best_d = d
                nearest = rd
        if nearest:
            rtype = "DRAINS_ALONG" if "drain" in asset.asset_type or "waterway" in asset.asset_type else (
                "RUNS_BENEATH_CORRIDOR" if "water" in asset.asset_type or "sewer" in asset.asset_type else "ADJACENT_TO"
            )
            db.add(AssetRelationship(
                source_asset_id=asset.id,
                target_asset_id=nearest.id,
                relationship_type=rtype,
                weight=round(max(0.2, 1.0 - best_d / 500.0), 2),
                evidence_note=f"Spatial corridor proximity ({best_d:.0f}m) within Ward ID {asset.ward_id}",
            ))
            rel_count += 1
    db.commit()
    print(f"Seeded {len(inserted_assets)} real Coimbatore infrastructure assets & {rel_count} graph edges.")


def seed_rainfall_and_costs(db):
    if (db.execute(select(func.count(RainfallRecord.id))).scalar() or 0) == 0:
        rf = pd.read_csv(PROC / "rainfall" / "coimbatore_rainfall_daily.csv")
        for _, row in rf.iterrows():
            db.add(RainfallRecord(
                observed_date=date.fromisoformat(str(row["date"])[:10]),
                precipitation_mm=float(row["precipitation_mm"]),
                rain_mm=float(row["rain_mm"]),
                precipitation_hours=float(row["precipitation_hours"]),
                temp_max_c=float(row["temp_max_c"]) if pd.notna(row["temp_max_c"]) else None,
                temp_min_c=float(row["temp_min_c"]) if pd.notna(row["temp_min_c"]) else None,
                monsoon_season=str(row["monsoon_season"]),
                rolling_7d_rain_mm=float(row["rolling_7d_rain_mm"]),
                heavy_rain_flag=bool(row["heavy_rain_flag"]),
                source_dataset=str(row["source_dataset"]),
            ))
        db.commit()

    if (db.execute(select(func.count(CostTable.id))).scalar() or 0) == 0:
        cf = pd.read_csv(PROC / "departments" / "repair_cost_catalog.csv")
        for _, row in cf.iterrows():
            db.add(CostTable(
                work_code=str(row["work_code"]),
                category=str(row["category"]),
                description=str(row["description"]),
                unit=str(row["unit"]),
                base_unit_cost_inr=float(row["base_unit_cost_inr"]),
                coimbatore_uplift_pct=float(row["coimbatore_corporation_uplift_pct"]),
                gst_overheads_pct=float(row["gst_and_overheads_pct"]),
                effective_unit_cost_inr=float(row["effective_unit_cost_inr"]),
                typical_cluster_units=float(row["typical_cluster_units"]),
                cost_source_type=str(row["cost_source_type"]),
                source_reference=str(row["source_reference"]),
            ))
        db.commit()


def _prepare_demo_images() -> dict[str, dict[str, list[Path]]]:
    """Return visually-verified dataset image paths grouped strictly by CCMC civic category."""
    mend = RAW / "existing_downloads" / "mendeley_zndzygc3p3" / "samples"
    wiki = RAW / "civic_datasets" / "wikimedia_civic"

    def _existing(paths: list[Path]) -> list[Path]:
        return [p for p in paths if p.exists()]

    return {
        "Pothole / Road Damage": {
            "before": _existing([
                mend / "class_c_1004" / "01_Img (367).jpg",
                mend / "class_c_1004" / "02_Img (368).jpg",
                mend / "class_c_1004" / "03_Img (369).jpg",
                mend / "class_c_1004" / "05_Img (371).jpg",
                wiki / "pothole" / "pothole_x00.jpg",
                wiki / "pothole" / "pothole_x03.jpg",
            ]),
            "after": _existing([
                wiki / "road_clean" / "road_clean_02.jpg",
                wiki / "road_clean" / "road_clean_03.jpg",
                wiki / "road_clean" / "road_clean_07.jpg",
                wiki / "road_clean" / "road_clean_08.jpg",
                mend / "garbage_yes_or_pothole" / "01_img (1).jpg",
                mend / "garbage_yes_or_pothole" / "02_img (10).jpg",
                mend / "garbage_yes_or_pothole" / "03_img (100).jpg",
                mend / "garbage_yes_or_pothole" / "05_img (1001).jpg",
            ]),
        },
        "Solid Waste / Garbage": {
            "before": _existing([
                mend / "class_d_713" / "01_IMG (698).jpg",
                mend / "class_d_713" / "02_IMG (699).jpg",
                mend / "class_d_713" / "03_IMG (700).jpg",
                mend / "class_d_713" / "04_IMG (701).jpg",
                mend / "class_d_713" / "06_IMG (703).jpg",
                wiki / "garbage_dump" / "garbage_dump_01.jpg",
                wiki / "garbage_dump" / "garbage_dump_04.jpg",
            ]),
            "after": _existing([
                mend / "garbage_no" / "01_Img (1).jpeg",
                mend / "garbage_no" / "04_Img (10).jpg",
                mend / "garbage_no" / "05_Img (100).jpeg",
                mend / "garbage_no" / "07_Img (101).jpeg",
                wiki / "road_clean" / "road_clean_02.jpg",
                wiki / "road_clean" / "road_clean_03.jpg",
                wiki / "road_clean" / "road_clean_08.jpg",
            ]),
        },
        "Street Light Failure": {
            "before": _existing([
                wiki / "streetlight_issue" / "streetlight_issue_04.jpg",
                wiki / "streetlight_issue" / "streetlight_issue_05.jpg",
                wiki / "streetlight_issue" / "streetlight_issue_06.jpg",
                wiki / "light_urban" / "light_urban_07.jpg",
            ]),
            "after": _existing([
                wiki / "streetlight_working" / "streetlight_working_01.jpg",
                wiki / "streetlight_working" / "streetlight_working_04.jpg",
                wiki / "streetlight_working" / "streetlight_working_05.jpg",
                wiki / "streetlight_working" / "streetlight_working_08.jpg",
            ]),
        },
        "Drainage Overflow / Flooding": {
            "before": _existing([
                wiki / "drain_urban" / "drain_urban_00.jpg",
                wiki / "drain_urban" / "drain_urban_01.jpg",
                wiki / "drain_urban" / "drain_urban_02.jpg",
                wiki / "drain_urban" / "drain_urban_03.jpg",
                wiki / "drain_urban" / "drain_urban_07.jpg",
                wiki / "drainage_flooding" / "drainage_flooding_06.jpg",
            ]),
            "after": _existing([
                wiki / "drainage_clean" / "drainage_clean_x01.jpg",
                wiki / "drainage_clean" / "drainage_clean_x02.jpg",
                wiki / "drainage_clean" / "drainage_clean_x04.jpg",
            ]),
        },
        "Water Supply / Pipe Leak": {
            "before": _existing([
                wiki / "water_leak" / "water_leak_02.jpg",
                wiki / "water_leak" / "water_leak_06.jpg",
                wiki / "water_leak" / "water_leak_07.jpg",
            ]),
            "after": _existing([
                wiki / "water_clean" / "water_clean_01.jpg",
                wiki / "water_clean" / "water_clean_x00.jpg",
                wiki / "water_clean" / "water_clean_x04.jpg",
                wiki / "water_clean" / "water_clean_x06.jpg",
            ]),
        },
        "Public Toilet / Sanitation": {
            "before": _existing([
                wiki / "sanitation_issue" / "sanitation_issue_x00.jpg",
                wiki / "sanitation_issue" / "sanitation_issue_x01.jpg",
                wiki / "sanitation_issue" / "sanitation_issue_x05.jpg",
                wiki / "sanitation_issue" / "sanitation_issue_x06.jpg",
                wiki / "sanitation_issue" / "sanitation_issue_x07.jpg",
            ]),
            "after": _existing([
                wiki / "sanitation_clean" / "sanitation_clean_01.jpg",
                wiki / "sanitation_clean" / "sanitation_clean_02.jpg",
                wiki / "sanitation_clean" / "sanitation_clean_04.jpg",
                wiki / "sanitation_clean" / "sanitation_clean_05.jpg",
                wiki / "sanitation_clean" / "sanitation_clean_07.jpg",
            ]),
        },
    }


def seed_users_and_synthetic_operations(db, wards: dict[int, Ward], depts: dict[str, Department]):
    if (db.execute(select(func.count(User.id))).scalar() or 0) > 0:
        return

    rng = random.Random(2026)
    imgs = _prepare_demo_images()
    now = datetime.now(timezone.utc)

    # 1. Users (SYNTHETIC DEMO)
    public_users = []
    citizens_spec = [
        ("Kavitha Sundaram", "+919842200001", 23, "ta"),
        ("Murugan Karthik", "+919842200002", 45, "ta"),
        ("Anitha Rajendran", "+919842200003", 71, "en"),
        ("Senthil Kumar", "+919842200004", 12, "ta"),
        ("Priya Dharshini", "+919842200005", 58, "ta"),
    ]
    for name, phone, wno, lang in citizens_spec:
        u = User(
            role="PUBLIC", full_name=name, phone=phone,
            password_hash=hash_password("otp-demo-only"),
            preferred_lang=lang, ward_id=wards[wno].id,
            otp_verified_at=now, is_synthetic=True,
        )
        db.add(u)
        public_users.append(u)

    workers_spec = [
        ("Aravindh Natarajan", "WRK-RDS-01", "CCMC_ROADS", 23, "+919842210001"),
        ("Deepa Balasubramanian", "WRK-SWD-01", "CCMC_SWD", 45, "+919842210002"),
        ("Suresh Babu", "WRK-WTR-01", "CCMC_WATER", 71, "+919842210003"),
        ("Meenakshi Velu", "WRK-SWM-01", "CCMC_SWM", 12, "+919842210004"),
        ("Prakash Mani", "WRK-ELC-01", "CCMC_ELEC", 58, "+919842210005"),
        ("Ramesh Krishnan", "WRK-HWY-01", "TN_HIGHWAYS", 30, "+919842210006"),
        ("Valliappan R", "WRK-WRD-01", "TN_WRD", 65, "+919842210007"),
    ]
    workers_by_dept: dict[str, User] = {}
    for name, wcode, dcode, wno, phone in workers_spec:
        u = User(
            role="WORKER", full_name=name, worker_code=wcode, phone=phone,
            password_hash=hash_password("Worker@2026"),
            preferred_lang="ta", department_id=depts[dcode].id,
            ward_id=wards[wno].id, is_synthetic=True,
        )
        db.add(u)
        workers_by_dept[dcode] = u

    admin_main = User(
        role="ADMIN_OFFICER", full_name="Dr. Selvamani (Commissioner Demo)",
        email="admin@makkalvoice.ccmc.gov.in", phone="+919842290001",
        password_hash=hash_password("Admin@2026"), preferred_lang="ta",
        mfa_enabled=True, is_synthetic=True,
    )
    admin_audit = User(
        role="ADMIN_OFFICER", full_name="Lakshmi Narayanan (Vigilance Audit Demo)",
        email="audit@makkalvoice.ccmc.gov.in", phone="+919842290002",
        password_hash=hash_password("Audit@2026"), preferred_lang="en",
        mfa_enabled=True, is_synthetic=True,
    )
    db.add_all([admin_main, admin_audit])
    db.flush()

    # 2. Seed realistic synthetic complaints placed inside REAL Coimbatore ward boundaries
    # Create dense hotspots for clustering (RS Puram / Gandhipuram / Peelamedu / Ukkadam / Singanallur)
    scenario_templates = [
        # Cluster 1: Ward 23 (Peelamedu / Avinashi Rd corridor) - Pothole cluster
        (23, "Pothole / Road Damage", "CCMC_ROADS", "Avinashi Road junction deep pothole cluster", "அவிநாசி சாலை சந்திப்பில் ஆழமான குழி", "HIGH", "IN_PROGRESS", 0.0005, 0.0004),
        (23, "Pothole / Road Damage", "CCMC_ROADS", "Peelamedu bus stop road crater causing traffic", "பீளமேடு பேருந்து நிறுத்தம் அருகே சாலை சேதம்", "HIGH", "ASSIGNED", 0.0009, 0.0007),
        (23, "Pothole / Road Damage", "CCMC_ROADS", "Waterlogged bitumen erosion near PSG Tech", "பி.எஸ்.ஜி அருகே தார் சாலை அரிப்பு", "CRITICAL", "SUBMITTED", 0.0012, 0.0006),
        (23, "Pothole / Road Damage", "TN_HIGHWAYS", "State Highway edge shoulder collapse near Hopes", "ஹோப்ஸ் கல்லூரி அருகே நெடுஞ்சாலை ஓரம் சரிவு", "HIGH", "DISPUTED", -0.0006, 0.0009),
        # Cluster 2: Ward 71 (Ukkadam / Valankulam) - Drainage & Waterlogging cluster
        (71, "Drainage Overflow / Flooding", "CCMC_SWD", "Ukkadam stormwater drain choked with silt", "உக்கடம் மழைநீர் வடிகால் தூர்ந்து நீர் தேக்கம்", "CRITICAL", "PING_PONG_FLAGGED", 0.0004, -0.0003),
        (71, "Drainage Overflow / Flooding", "CCMC_SWD", "Valankulam bund culvert overflowing after rain", "வாலாங்குளம் மதகு மழைநீர் கசிவு", "HIGH", "ASSIGNED", 0.0008, -0.0007),
        (71, "Drainage Overflow / Flooding", "TN_WRD", "Canal inlet blocked near Ukkadam bypass", "உக்கடம் புறவழிச்சாலை வாய்க்கால் அடைப்பு", "CRITICAL", "DISPUTED", 0.0011, -0.0005),
        # Cluster 3: Ward 45 (Gandhipuram / Cross Cut Rd) - Solid Waste & Streetlight
        (45, "Solid Waste / Garbage", "CCMC_SWM", "Overflowing secondary garbage bin at Cross Cut Rd", "கிராஸ் கட் சாலையில் குப்பைத் தொட்டி நிரம்பி வழிகிறது", "HIGH", "REPAIR_UPLOADED", 0.0003, 0.0005),
        (45, "Solid Waste / Garbage", "CCMC_SWM", "Uncollected commercial waste heap near bus stand", "காந்திபுரம் பேருந்து நிலையம் அருகே குப்பை குவியல்", "MEDIUM", "VERIFIED_CLOSED", 0.0007, 0.0002),
        (45, "Solid Waste / Garbage", "CCMC_SWM", "Market vegetable waste dumping on side lane", "சந்தை பக்கவாட்டு தெருவில் கழிவு கொட்டல்", "HIGH", "ASSIGNED", 0.0005, 0.0009),
        # Cluster 4: Ward 58 (Singanallur) - Water supply & UGD multi-dept
        (58, "Water Supply / Pipe Leak", "CCMC_WATER", "Drinking water main pipe leak undermining road", "குடிநீர் குழாய் உடைந்து சாலை சேதம்", "CRITICAL", "IN_PROGRESS", -0.0004, 0.0005),
        (58, "Water Supply / Pipe Leak", "CCMC_WATER", "Low pressure and turbid water in Singanallur West", "சிங்காநல்லூர் மேற்கில் கலங்கிய குடிநீர்", "HIGH", "VERIFIED_CLOSED", -0.0008, 0.0002),
        (58, "Street Light Failure", "CCMC_ELEC", "8 LED street lights out along Trichy Rd stretch", "திருச்சி சாலையில் 8 தெருவிளக்குகள் எரியவில்லை", "HIGH", "REPAIR_UPLOADED", 0.0006, -0.0004),
    ]

    # Add 27 more distributed across wards for rich 40-ticket dataset
    extra_wards = [1, 4, 7, 10, 12, 15, 18, 22, 27, 30, 34, 38, 42, 48, 52, 56, 61, 65, 68, 74, 79, 83, 88, 92, 95, 98, 100]
    cats = [
        ("Pothole / Road Damage", "CCMC_ROADS", "Road surface pothole & uneven patch", "சாலையில் குழி மற்றும் சமநிலையற்ற தளம்"),
        ("Drainage Overflow / Flooding", "CCMC_SWD", "Blocked roadside stormwater drain", "சாலையோர மழைநீர் வடிகால் அடைப்பு"),
        ("Solid Waste / Garbage", "CCMC_SWM", "Garbage accumulation at street corner", "தெரு முனையில் குப்பை சேகரிப்பு தாமதம்"),
        ("Water Supply / Pipe Leak", "CCMC_WATER", "Distribution valve leakage wasting water", "குடிநீர் வால்வு கசிவு"),
        ("Street Light Failure", "CCMC_ELEC", "Non-functional street light pole", "செயல்படாத தெருவிளக்கு கம்பம்"),
        ("Public Toilet / Sanitation", "CCMC_HEALTH", "Public sanitation facility requires cleaning", "பொது கழிப்பறை சுகாதார பராமரிப்பு தேவை"),
    ]
    statuses = ["SUBMITTED", "ASSIGNED", "IN_PROGRESS", "REPAIR_UPLOADED", "VERIFIED_CLOSED", "CITIZEN_DISPUTED"]
    for idx, wno in enumerate(extra_wards):
        cat, dcode, en_t, ta_t = cats[idx % len(cats)]
        sev = ["LOW", "MEDIUM", "HIGH", "CRITICAL"][idx % 4]
        st = statuses[(idx + idx // len(cats)) % len(statuses)]
        scenario_templates.append((
            wno, cat, dcode,
            f"Ward {wno}: {en_t}",
            f"வார்டு {wno}: {ta_t}",
            sev, st,
            rng.uniform(-0.003, 0.003), rng.uniform(-0.003, 0.003),
        ))

    complaints_out: list[Complaint] = []
    dup_phash_shared = "f0f0c3c3a5a59696"
    for idx, (wno, cat, dcode, title_en, title_ta, sev, status, dlat, dlon) in enumerate(scenario_templates, start=1):
        w = wards[wno]
        lat = round(w.centroid_lat + dlat, 6)
        lon = round(w.centroid_lon + dlon, 6)
        citizen = public_users[idx % len(public_users)]
        created = now - timedelta(days=rng.randint(1, 35), hours=rng.randint(0, 23))
        closed_at = (created + timedelta(hours=rng.randint(8, 96))) if status == "VERIFIED_CLOSED" else None

        # Strictly attach category-matching dataset images (never mix categories across complaints)
        cat_pool = imgs.get(cat) or {}
        before_list = cat_pool.get("before", [])
        after_list = cat_pool.get("after", [])
        before_src: Path | None = before_list[idx % len(before_list)] if before_list else None
        after_src: Path | None = after_list[idx % len(after_list)] if after_list else None

        is_suspicious = idx in (18, 25) and before_src is not None
        phash = dup_phash_shared if is_suspicious else (f"{idx:016x}" if before_src else None)
        ver_status = (
            "REJECTED" if is_suspicious
            else ("VERIFIED_CLOSED" if status == "VERIFIED_CLOSED"
                  else ("ELIGIBLE_FOR_VERIFICATION" if status == "REPAIR_UPLOADED" and after_src else "MANUAL_REVIEW"))
        )
        ping_cnt = 3 if status == "PING_PONG_FLAGGED" else (2 if status == "DISPUTED" else (1 if idx % 7 == 0 else 0))

        comp = Complaint(
            ticket_number=f"MV-CBE-2026-{idx:04d}",
            citizen_id=citizen.id,
            ward_id=w.id,
            primary_department_id=depts[dcode].id,
            category=cat,
            title=title_en if citizen.preferred_lang == "en" else title_ta,
            description=f"[SYNTHETIC DEMO] {title_en}. Reported in {w.zone_name}, Ward {wno} ({lat}, {lon}).",
            language=citizen.preferred_lang,
            severity=sev,
            status=status,
            latitude=lat,
            longitude=lon,
            location=from_shape(Point(lon, lat), srid=4326),
            address_text=f"Ward {wno}, {w.zone_name}, Coimbatore",
            consent_given=True,
            media_urls_json=[],
            image_phash=phash,
            exif_lat=(lat if not is_suspicious else 13.0827) if before_src else None,
            exif_lon=(lon if not is_suspicious else 80.2707) if before_src else None,
            exif_timestamp=created.isoformat() if before_src else None,
            verification_status=ver_status,
            verification_notes=(
                "Duplicate image hash & GPS mismatch flagged for human review" if is_suspicious
                else ("Category-matched evidence attached" if before_src else "No demo photograph for this category; awaiting real upload")
            ),
            is_flagged_suspicious=is_suspicious,
            ping_pong_count=ping_cnt,
            is_ping_pong_flagged=ping_cnt > 2,
            is_synthetic=True,
            data_origin="SYNTHETIC_DEMO",
            created_at=created,
            updated_at=created + timedelta(hours=6),
            closed_at=closed_at,
        )
        db.add(comp)
        db.flush()
        complaints_out.append(comp)

        before_url: str | None = None
        before_ev: ComplaintEvidence | None = None
        if before_src and before_src.exists():
            bdir = UPLOADS / "complaints" / str(comp.id) / "before"
            bdir.mkdir(parents=True, exist_ok=True)
            bdst = bdir / f"before_{comp.id}{before_src.suffix.lower()}"
            shutil.copy2(before_src, bdst)
            before_url = f"/uploads/complaints/{comp.id}/before/{bdst.name}"
            comp.media_urls_json = [before_url]
            before_ev = ComplaintEvidence(
                complaint_id=comp.id,
                uploader_user_id=citizen.id,
                uploader_role="PUBLIC",
                evidence_role="BEFORE",
                file_url=before_url,
                original_filename=bdst.name,
                mime_type="image/jpeg",
                phash=phash,
                exif_lat=comp.exif_lat,
                exif_lon=comp.exif_lon,
                exif_timestamp=comp.exif_timestamp,
                is_synthetic=True,
                created_at=created,
            )
            db.add(before_ev)
            db.flush()

        # Assignments (including multi-department on #1, #5, #11)
        w_user = workers_by_dept.get(dcode)
        lead_assign = ComplaintAssignment(
            complaint_id=comp.id,
            department_id=depts[dcode].id,
            assigned_worker_id=w_user.id if w_user else None,
            role_type="LEAD",
            subtask_title=f"Lead remediation: {cat}",
            status="COMPLETED" if status in ("REPAIR_UPLOADED", "VERIFIED_CLOSED") else ("IN_PROGRESS" if status == "IN_PROGRESS" else "PENDING"),
            due_at=created + timedelta(hours=depts[dcode].sla_hours),
            completed_at=closed_at,
            created_at=created,
        )
        db.add(lead_assign)
        db.flush()

        if idx in (1, 5, 11):
            sup_code = "CCMC_SWD" if dcode == "CCMC_ROADS" else "CCMC_ROADS"
            db.add(ComplaintAssignment(
                complaint_id=comp.id,
                department_id=depts[sup_code].id,
                assigned_worker_id=workers_by_dept[sup_code].id,
                role_type="SUPPORTING",
                subtask_title="Supporting trench/drain reinstatement",
                status="IN_PROGRESS" if idx == 11 else "PENDING",
                due_at=created + timedelta(hours=72),
                created_at=created,
            ))

        # Transfers & ping-pong history
        if ping_cnt > 0:
            chain = ["CCMC_ROADS", "CCMC_SWD", "TN_HIGHWAYS", "CCMC_ROADS"]
            for t_i in range(ping_cnt):
                fd = depts[chain[t_i % len(chain)]].id
                td = depts[chain[(t_i + 1) % len(chain)]].id
                db.add(ComplaintTransfer(
                    complaint_id=comp.id,
                    assignment_id=lead_assign.id,
                    from_department_id=fd,
                    to_department_id=td,
                    actor_user_id=workers_by_dept[chain[t_i % len(chain)]].id if chain[t_i % len(chain)] in workers_by_dept else admin_main.id,
                    action_type="REJECTION" if t_i % 2 == 0 else "TRANSFER",
                    reason=f"Boundary jurisdiction ambiguity transfer #{t_i+1} along arterial drain/road corridor",
                    transfer_index=t_i + 1,
                    created_at=created + timedelta(hours=4 * (t_i + 1)),
                ))

        # Ownership disputes on DISPUTED & PING_PONG_FLAGGED
        if status in ("DISPUTED", "PING_PONG_FLAGGED"):
            db.add(OwnershipDispute(
                complaint_id=comp.id,
                raised_by_user_id=w_user.id if w_user else admin_main.id,
                candidate_departments_json=[
                    {"department_code": dcode, "score": 0.74, "reason": "Nearest mapped corridor asset"},
                    {"department_code": "CCMC_SWD" if dcode != "CCMC_SWD" else "TN_WRD", "score": 0.61, "reason": "Adjacent drainage network"},
                ],
                ai_recommended_dept_id=depts[dcode].id,
                ai_confidence=0.78,
                ai_reasoning=f"Corridor asset proximity + keyword match indicates {depts[dcode].name} as lead agency.",
                nearby_assets_json=[{"asset_type": "road", "name": f"Ward {wno} arterial corridor", "distance_m": 18}],
                status="OPEN",
                created_at=created + timedelta(hours=10),
            ))

        # Repair proofs & citizen confirmations (only when matching category after_src exists)
        if status in ("REPAIR_UPLOADED", "VERIFIED_CLOSED", "CITIZEN_DISPUTED") and after_src and after_src.exists():
            fast_closure = (idx == 20)
            proof_res = "NOT_RESOLVED" if status == "CITIZEN_DISPUTED" else ("MANUAL_REVIEW" if fast_closure else "ELIGIBLE_FOR_VERIFICATION")
            adir = UPLOADS / "complaints" / str(comp.id) / "after"
            adir.mkdir(parents=True, exist_ok=True)
            adst = adir / f"after_{comp.id}{after_src.suffix.lower()}"
            shutil.copy2(after_src, adst)
            after_url = f"/uploads/complaints/{comp.id}/after/{adst.name}"
            after_ev = ComplaintEvidence(
                complaint_id=comp.id,
                uploader_user_id=w_user.id if w_user else workers_by_dept["CCMC_ROADS"].id,
                uploader_role="WORKER",
                evidence_role="AFTER",
                file_url=after_url,
                original_filename=adst.name,
                mime_type="image/jpeg",
                phash=f"af{idx:014x}",
                exif_lat=lat,
                exif_lon=lon,
                exif_timestamp=(created + timedelta(minutes=12 if fast_closure else 1440)).isoformat(),
                is_synthetic=True,
                created_at=created + timedelta(minutes=12 if fast_closure else 1440),
            )
            db.add(after_ev)
            db.flush()
            db.add(RepairProof(
                complaint_id=comp.id,
                assignment_id=lead_assign.id,
                worker_id=w_user.id if w_user else workers_by_dept["CCMC_ROADS"].id,
                before_evidence_id=before_ev.id if before_ev else None,
                after_evidence_id=after_ev.id,
                before_image_url=before_url,
                after_image_url=after_url,
                after_phash=f"af{idx:014x}",
                ssim_similarity=0.38 if proof_res == "ELIGIBLE_FOR_VERIFICATION" else 0.94,
                histogram_diff=0.52 if proof_res == "ELIGIBLE_FOR_VERIFICATION" else 0.04,
                exif_lat=lat,
                exif_lon=lon,
                exif_timestamp=(created + timedelta(minutes=12 if fast_closure else 1440)).isoformat(),
                distance_from_complaint_m=8.5 if not fast_closure else 420.0,
                image_match_result="MATCHED",
                problem_resolution_result="RESOLVED" if proof_res == "ELIGIBLE_FOR_VERIFICATION" else "NOT_RESOLVED",
                verification_result=proof_res,
                verification_reason="Matched category & scene with repair resolution" if proof_res == "ELIGIBLE_FOR_VERIFICATION" else "Before/after near-identical or GPS distance anomaly",
                notes="Site restored and compacted" if proof_res == "ELIGIBLE_FOR_VERIFICATION" else "Closed rapidly",
                is_synthetic=True,
                created_at=created + timedelta(minutes=12 if fast_closure else 1440),
            ))
        if status in ("VERIFIED_CLOSED", "CITIZEN_DISPUTED"):
            db.add(CitizenConfirmation(
                complaint_id=comp.id,
                citizen_id=citizen.id,
                confirmed=(status == "VERIFIED_CLOSED"),
                rating=5 if status == "VERIFIED_CLOSED" else 1,
                feedback="Repair completed cleanly" if status == "VERIFIED_CLOSED" else "Issue persists after rain",
                created_at=created + timedelta(hours=36),
            ))

    # 3. Notifications & initial audit log
    db.add(Notification(
        user_id=public_users[0].id,
        complaint_id=complaints_out[0].id,
        notification_type="STATUS_UPDATE",
        title="Complaint MV-CBE-2026-0001 In Progress",
        title_ta="புகார் MV-CBE-2026-0001 பணியில் உள்ளது",
        message="Assigned to CCMC Engineering & Roads Wing (Lead) and Stormwater Drain Wing.",
        message_ta="கோவை மாநகராட்சி சாலைகள் மற்றும் வடிகால் பிரிவுகளுக்கு ஒதுக்கப்பட்டுள்ளது.",
        created_at=now - timedelta(hours=2),
    ))
    db.add(Notification(
        user_id=admin_main.id,
        complaint_id=complaints_out[4].id,
        notification_type="PING_PONG_ALERT",
        title="Ping-Pong Alert (>2 Transfers): MV-CBE-2026-0005",
        title_ta="பலமுறை துறை மாற்ற எச்சரிக்கை: MV-CBE-2026-0005",
        message="Ticket bounced 3 times across Roads/SWD/Highways; AI Dispute Resolver ready.",
        message_ta="புகார் 3 முறை மாற்றப்பட்டுள்ளது; AI தீர்வு பரிந்துரை தயார்.",
        created_at=now - timedelta(hours=1),
    ))
    db.add(AuditLog(
        actor_user_id=admin_main.id,
        actor_role="SYSTEM_SEED",
        action="INITIAL_DATABASE_SEED",
        entity_type="SYSTEM",
        entity_id="CCMC_PILOT",
        details_json={"wards": len(wards), "departments": len(depts), "synthetic_complaints": len(complaints_out)},
        created_at=now,
    ))
    db.commit()

    # Export synthetic records into data/synthetic/* for clear provenance
    for sub in ("users", "complaints", "transfers", "evidence"):
        (SYNTH / sub).mkdir(parents=True, exist_ok=True)
    (SYNTH / "users" / "demo_users.json").write_text(json.dumps({
        "is_synthetic": True,
        "note": "SYNTHETIC DEMO ACCOUNTS ONLY",
        "public_sample_phones": [c[1] for c in citizens_spec],
        "workers": [{"worker_code": w[1], "dept": w[2]} for w in workers_spec],
        "admins": ["admin@makkalvoice.ccmc.gov.in", "audit@makkalvoice.ccmc.gov.in"],
    }, indent=2), encoding="utf-8")
    (SYNTH / "complaints" / "synthetic_complaints.json").write_text(json.dumps([
        {
            "ticket_number": c.ticket_number, "category": c.category, "status": c.status,
            "ward_id": c.ward_id, "lat": c.latitude, "lon": c.longitude,
            "is_synthetic": True, "data_origin": "SYNTHETIC_DEMO",
        }
        for c in complaints_out
    ], indent=2), encoding="utf-8")
    print(f"Seeded {len(complaints_out)} synthetic Coimbatore complaints and demo users.")


def run_seed():
    db = SessionLocal()
    try:
        _, wards = seed_geography(db)
        depts = seed_departments(db)
        seed_infrastructure(db, wards, depts)
        seed_rainfall_and_costs(db)
        seed_users_and_synthetic_operations(db, wards, depts)
        print("MakkalVoice database seeding complete.")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
