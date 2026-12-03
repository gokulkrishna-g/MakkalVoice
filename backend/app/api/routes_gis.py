"""GIS, Ward Boundary, OSM Road/Infrastructure, Department, and Dataset Status endpoints."""
from __future__ import annotations

import json
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.db.session import get_db
from app.models.models import (
    Complaint,
    CostTable,
    Department,
    InfrastructureAsset,
    RainfallRecord,
    Ward,
)
from app.services.ownership_service import analyze_ownership, build_infrastructure_graph

router = APIRouter(prefix="/api/gis", tags=["GIS & Datasets"])


@router.get("/wards")
def get_wards_geojson(zone: Optional[str] = None, db: Session = Depends(get_db)):
    """Return real CCMC 100 ward boundaries as GeoJSON FeatureCollection directly from PostGIS."""
    sql = """
        SELECT id, ward_number, ward_name, ward_name_ta, ward_lgd_code,
               zone_name, zone_name_ta, area_sq_km, centroid_lat, centroid_lon,
               source_dataset, ST_AsGeoJSON(boundary)::json AS geometry
        FROM wards
    """
    params = {}
    if zone:
        sql += " WHERE zone_name = :zone"
        params["zone"] = zone
    sql += " ORDER BY ward_number"
    rows = db.execute(text(sql), params).mappings().all()

    # Include live complaint counts per ward
    counts = dict(
        db.execute(select(Complaint.ward_id, func.count(Complaint.id)).group_by(Complaint.ward_id)).all()
    )
    features = []
    for r in rows:
        features.append({
            "type": "Feature",
            "geometry": r["geometry"],
            "properties": {
                "id": r["id"],
                "ward_number": r["ward_number"],
                "ward_name": r["ward_name"],
                "ward_name_ta": r["ward_name_ta"],
                "ward_lgd_code": r["ward_lgd_code"],
                "zone_name": r["zone_name"],
                "zone_name_ta": r["zone_name_ta"],
                "area_sq_km": r["area_sq_km"],
                "centroid_lat": r["centroid_lat"],
                "centroid_lon": r["centroid_lon"],
                "complaint_count": counts.get(r["id"], 0),
                "source_dataset": r["source_dataset"],
                "data_origin": "REAL_CCMC_WARD_KML",
            },
        })
    return {
        "type": "FeatureCollection",
        "source": "CCMC Ward Boundary KML (100 wards)",
        "data_origin": "REAL",
        "features": features,
    }


@router.get("/roads")
def get_roads_geojson(
    ward_id: Optional[int] = None,
    highway_class: Optional[str] = None,
    limit: int = Query(default=600, le=2000),
    db: Session = Depends(get_db),
):
    sql = """
        SELECT id, asset_code, name, highway_class, ward_id,
               candidate_department_name, ownership_verification_status,
               ownership_confidence, length_m, source_dataset,
               ST_AsGeoJSON(geom)::json AS geometry
        FROM infrastructure_assets
        WHERE asset_type = 'road'
    """
    params: dict = {"lim": limit}
    if ward_id is not None:
        sql += " AND ward_id = :ward_id"
        params["ward_id"] = ward_id
    if highway_class:
        sql += " AND highway_class = :hw"
        params["hw"] = highway_class
    sql += " ORDER BY id LIMIT :lim"
    rows = db.execute(text(sql), params).mappings().all()
    return {
        "type": "FeatureCollection",
        "source": "OpenStreetMap Overpass (ODbL 1.0)",
        "data_origin": "REAL",
        "features": [
            {
                "type": "Feature",
                "geometry": r["geometry"],
                "properties": {
                    "id": r["id"],
                    "asset_code": r["asset_code"],
                    "name": r["name"],
                    "highway_class": r["highway_class"],
                    "ward_id": r["ward_id"],
                    "candidate_department": r["candidate_department_name"],
                    "ownership_verification_status": r["ownership_verification_status"],
                    "ownership_confidence": r["ownership_confidence"],
                    "length_m": r["length_m"],
                },
            }
            for r in rows
        ],
    }


@router.get("/infrastructure")
def get_infrastructure_geojson(
    ward_id: Optional[int] = None,
    asset_type: Optional[str] = None,
    limit: int = Query(default=400, le=1000),
    db: Session = Depends(get_db),
):
    sql = """
        SELECT id, asset_code, asset_type, name, ward_id,
               candidate_department_name, ownership_verification_status,
               ownership_confidence, centroid_lat, centroid_lon, source_dataset,
               ST_AsGeoJSON(geom)::json AS geometry
        FROM infrastructure_assets
        WHERE asset_type != 'road'
    """
    params: dict = {"lim": limit}
    if ward_id is not None:
        sql += " AND ward_id = :ward_id"
        params["ward_id"] = ward_id
    if asset_type:
        sql += " AND asset_type = :atype"
        params["atype"] = asset_type
    sql += " ORDER BY id LIMIT :lim"
    rows = db.execute(text(sql), params).mappings().all()
    return {
        "type": "FeatureCollection",
        "source": "OpenStreetMap Overpass Waterways, Drains & Utilities",
        "data_origin": "REAL",
        "features": [
            {
                "type": "Feature",
                "geometry": r["geometry"],
                "properties": {
                    "id": r["id"],
                    "asset_code": r["asset_code"],
                    "asset_type": r["asset_type"],
                    "name": r["name"],
                    "ward_id": r["ward_id"],
                    "candidate_department": r["candidate_department_name"],
                    "ownership_verification_status": r["ownership_verification_status"],
                    "ownership_confidence": r["ownership_confidence"],
                },
            }
            for r in rows
        ],
    }


@router.get("/departments")
def list_departments(db: Session = Depends(get_db)):
    rows = db.execute(select(Department).order_by(Department.id)).scalars().all()
    return [
        {
            "id": d.id,
            "code": d.code,
            "name": d.name,
            "name_ta": d.name_ta,
            "parent_agency": d.parent_agency,
            "jurisdiction_scope": d.jurisdiction_scope,
            "sla_hours": d.sla_hours,
            "is_external_state": d.is_external_state,
            "source_reference": d.source_reference,
        }
        for d in rows
    ]


@router.get("/ownership-graph")
def get_ownership_graph(ward_id: Optional[int] = None, db: Session = Depends(get_db)):
    return build_infrastructure_graph(db, ward_id=ward_id)


@router.get("/ownership-preview")
def preview_ownership(
    lat: float,
    lon: float,
    category: str = "Pothole / Road Damage",
    title: str = "Road issue",
    description: str = "Civic issue",
    db: Session = Depends(get_db),
):
    return analyze_ownership(db, title=title, description=description, category=category, lat=lat, lon=lon)


@router.get("/datasets-status")
def get_datasets_status(db: Session = Depends(get_db)):
    """Return transparent provenance, acquisition, quality reports, and live DB counts."""
    meta_dir = BASE_DIR / "data" / "metadata"
    acq_path = meta_dir / "acquisition_log.json"
    qc_path = meta_dir / "data_quality_report.json"
    s2_path = BASE_DIR / "data" / "raw" / "state_gis" / "copernicus_sentinel2_coimbatore_catalog.json"
    layer_csv = BASE_DIR / "data" / "processed" / "departments" / "tn_state_gis_layers_clean.csv"

    acq_log = json.loads(acq_path.read_text(encoding="utf-8")) if acq_path.exists() else []
    qc_log = json.loads(qc_path.read_text(encoding="utf-8")) if qc_path.exists() else []
    s2_scenes = []
    if s2_path.exists():
        s2_raw = json.loads(s2_path.read_text(encoding="utf-8")).get("value", [])
        s2_scenes = [
            {
                "name": s.get("Name"),
                "start_date": (s.get("ContentDate") or {}).get("Start"),
                "size_mb": round((s.get("ContentLength") or 0) / (1024 * 1024), 1),
            }
            for s in s2_raw[:5]
        ]

    tn_layers_count = len(pd.read_csv(layer_csv)) if layer_csv.exists() else 0

    return {
        "database_counts": {
            "wards_real": db.execute(select(func.count(Ward.id))).scalar() or 0,
            "departments": db.execute(select(func.count(Department.id))).scalar() or 0,
            "infrastructure_assets_real": db.execute(select(func.count(InfrastructureAsset.id))).scalar() or 0,
            "rainfall_days_real": db.execute(select(func.count(RainfallRecord.id))).scalar() or 0,
            "cost_catalog_items": db.execute(select(func.count(CostTable.id))).scalar() or 0,
            "complaints_total": db.execute(select(func.count(Complaint.id))).scalar() or 0,
            "complaints_synthetic": db.execute(select(func.count(Complaint.id)).where(Complaint.is_synthetic == True)).scalar() or 0,
            "complaints_real_citizen": db.execute(select(func.count(Complaint.id)).where(Complaint.is_synthetic == False)).scalar() or 0,
            "tn_state_gis_layers_cataloged": tn_layers_count,
        },
        "acquisition_log": acq_log,
        "quality_checks": qc_log,
        "sentinel2_latest_coimbatore_scenes": s2_scenes,
    }
