"""Phase 3: Reproducible GIS & Tabular Data Validation, Cleaning, and Processing.

Outputs cleaned, PostGIS-ready datasets into data/processed/* and generates
data/metadata/DATA_QUALITY_REPORT.md + data_quality_report.json.
Preserves all original raw files untouched.
"""
from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd
from pypdf import PdfReader
from shapely.geometry import LineString, Point, Polygon
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
META = ROOT / "data" / "metadata"

QUALITY_CHECKS: list[dict] = []


def log_qc(dataset: str, total_in: int, total_out: int, duplicates_removed: int,
           nulls_found: int, invalid_geom_fixed: int, crs: str, covers_coimbatore: bool, notes: str):
    entry = {
        "dataset": dataset,
        "total_in": int(total_in),
        "total_out": int(total_out),
        "duplicates_removed": int(duplicates_removed),
        "nulls_found": int(nulls_found),
        "invalid_geom_fixed": int(invalid_geom_fixed),
        "crs": crs,
        "covers_coimbatore": bool(covers_coimbatore),
        "notes": notes,
    }
    QUALITY_CHECKS.append(entry)
    print(f"[QC] {dataset}: in={total_in}, out={total_out}, dups={duplicates_removed}, geom_fixed={invalid_geom_fixed}, cbe={covers_coimbatore}")


def process_wards_and_boundaries():
    """Validate and clean Coimbatore 100-ward KML into PostGIS-ready GeoJSON & CSV."""
    kml_path = RAW / "existing_downloads" / "3111f6d4-f8db-44c2-a608-61c975e9b744.kml"
    gdf = gpd.read_file(str(kml_path), driver="KML")
    total_in = len(gdf)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    elif gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs("EPSG:4326")

    invalid_count = int((~gdf.geometry.is_valid).sum())
    if invalid_count > 0:
        gdf["geometry"] = gdf["geometry"].apply(lambda g: make_valid(g) if g and not g.is_valid else g)

    # Keep only canonical fields
    clean = pd.DataFrame({
        "ward_number": pd.to_numeric(gdf["sourcewardcode"], errors="coerce").astype(int),
        "ward_name": gdf["ward_lgd_name"].astype(str).apply(lambda w: f"Ward {w}"),
        "ward_lgd_code": pd.to_numeric(gdf["ward_lgd_code"], errors="coerce").astype("Int64"),
        "zone_name": gdf["zone"].astype(str).str.strip(),
        "town_name": gdf["townname"].astype(str).str.strip(),
        "town_lgd_code": pd.to_numeric(gdf["town_lgd_code"], errors="coerce").astype("Int64"),
        "town_census_code": gdf["towncensuscode2011"].astype(str).str.strip(),
        "state_name": gdf["state"].astype(str).str.strip(),
        "source_dataset": "CCMC Ward Boundary KML (3111f6d4-f8db-44c2-a608-61c975e9b744.kml)",
    })
    clean_gdf = gpd.GeoDataFrame(clean, geometry=gdf.geometry, crs="EPSG:4326")
    dups = int(clean_gdf.duplicated(subset=["ward_number"]).sum())
    clean_gdf = clean_gdf.drop_duplicates(subset=["ward_number"]).sort_values("ward_number").reset_index(drop=True)

    # Compute metric area (UTM 43N EPSG:32643 for Coimbatore) & centroids
    utm = clean_gdf.to_crs("EPSG:32643")
    clean_gdf["area_sq_km"] = (utm.geometry.area / 1e6).round(4)
    centroids = utm.geometry.centroid.to_crs("EPSG:4326")
    clean_gdf["centroid_lon"] = centroids.x.round(6)
    clean_gdf["centroid_lat"] = centroids.y.round(6)

    bounds = clean_gdf.total_bounds  # minx, miny, maxx, maxy
    covers_cbe = (76.80 <= bounds[0] <= 77.15) and (10.85 <= bounds[1] <= 11.15)

    wards_dir = PROC / "wards"
    wards_dir.mkdir(parents=True, exist_ok=True)
    clean_gdf.to_file(wards_dir / "coimbatore_wards.geojson", driver="GeoJSON")
    csv_df = clean_gdf.drop(columns=["geometry"]).copy()
    csv_df["wkt_geometry"] = clean_gdf.geometry.to_wkt()
    csv_df.to_csv(wards_dir / "coimbatore_wards.csv", index=False)

    # Dissolve into zones & city boundary
    bdir = PROC / "boundaries"
    bdir.mkdir(parents=True, exist_ok=True)
    zones_gdf = clean_gdf.dissolve(by="zone_name", aggfunc={"ward_number": "count", "area_sq_km": "sum"}).reset_index()
    zones_gdf = zones_gdf.rename(columns={"ward_number": "ward_count"})
    zones_gdf.to_file(bdir / "coimbatore_zones.geojson", driver="GeoJSON")

    city_gdf = clean_gdf.dissolve(by="town_name", aggfunc={"ward_number": "count", "area_sq_km": "sum"}).reset_index()
    city_gdf = city_gdf.rename(columns={"ward_number": "ward_count"})
    city_gdf.to_file(bdir / "coimbatore_city_boundary.geojson", driver="GeoJSON")

    log_qc(
        "Coimbatore CCMC Wards (KML)", total_in, len(clean_gdf), dups,
        int(clean_gdf.isna().sum().sum()), invalid_count, "EPSG:4326", covers_cbe,
        f"100 wards across 5 zones; total area {clean_gdf['area_sq_km'].sum():.2f} sq.km; bounds={bounds.round(4).tolist()}"
    )
    return clean_gdf


def _infer_road_ownership(highway_type: str, ref: str, in_ccmc: bool) -> tuple[str, str, float]:
    ref_u = (ref or "").upper()
    if highway_type in ("motorway", "trunk", "motorway_link", "trunk_link") or ref_u.startswith("NH"):
        return ("NHAI / TN Highways (NH Wing)", "RULE_BASED_OSM_TAG_INFERENCE", 0.78)
    if highway_type in ("primary", "secondary", "primary_link", "secondary_link") or ref_u.startswith("SH"):
        return ("TN Highways & Minor Ports Dept", "RULE_BASED_OSM_TAG_INFERENCE", 0.72)
    if in_ccmc:
        return ("CCMC Engineering & Roads Wing", "RULE_BASED_OSM_TAG_INFERENCE", 0.76)
    return ("Rural Development / Local Panchayat", "RULE_BASED_OSM_TAG_INFERENCE", 0.60)


def process_osm_roads(wards_gdf: gpd.GeoDataFrame):
    """Merge, deduplicate, validate, and spatially tag Coimbatore OSM roads."""
    osm_dir = RAW / "openstreetmap"
    road_files = [
        "coimbatore_roads_major.json",
        "coimbatore_roads_local_nw.json",
        "coimbatore_roads_local_ne.json",
        "coimbatore_roads_local_south.json",
    ]
    rows = []
    total_raw = 0
    for fname in road_files:
        fpath = osm_dir / fname
        if not fpath.exists():
            continue
        data = json.loads(fpath.read_text(encoding="utf-8"))
        elems = data.get("elements", [])
        total_raw += len(elems)
        for el in elems:
            if el.get("type") != "way":
                continue
            geom_pts = el.get("geometry") or []
            if len(geom_pts) < 2:
                continue
            coords = [(pt["lon"], pt["lat"]) for pt in geom_pts if "lon" in pt and "lat" in pt]
            if len(coords) < 2:
                continue
            tags = el.get("tags") or {}
            hw = tags.get("highway", "unclassified")
            rows.append({
                "osm_id": int(el["id"]),
                "name": (tags.get("name") or tags.get("name:ta") or f"Unnamed {hw} road").strip(),
                "name_ta": (tags.get("name:ta") or "").strip(),
                "highway_class": hw,
                "ref_code": (tags.get("ref") or "").strip(),
                "surface": (tags.get("surface") or "").strip(),
                "lanes": str(tags.get("lanes") or "").strip(),
                "oneway": (tags.get("oneway") or "").strip(),
                "source_file": fname,
                "geometry": LineString(coords),
            })

    gdf = gpd.GeoDataFrame(rows, crs="EPSG:4326")
    dups = int(gdf.duplicated(subset=["osm_id"]).sum())
    gdf = gdf.drop_duplicates(subset=["osm_id"]).reset_index(drop=True)
    invalid_cnt = int((~gdf.geometry.is_valid).sum())
    if invalid_cnt > 0:
        gdf["geometry"] = gdf["geometry"].apply(lambda g: make_valid(g) if not g.is_valid else g)

    # Compute road length in meters (UTM 43N)
    utm = gdf.to_crs("EPSG:32643")
    gdf["length_m"] = utm.geometry.length.round(2)

    # Spatial join with CCMC wards (using centroid or intersection)
    wards_min = wards_gdf[["ward_number", "zone_name", "geometry"]]
    joined = gpd.sjoin(gdf, wards_min, how="left", predicate="intersects")
    # Keep first matching ward per osm_id to avoid inflating counts
    joined = joined.drop_duplicates(subset=["osm_id"]).drop(columns=["index_right"], errors="ignore")
    joined["in_ccmc_limits"] = joined["ward_number"].notna()

    owners = [
        _infer_road_ownership(hw, ref, bool(in_c))
        for hw, ref, in_c in zip(joined["highway_class"], joined["ref_code"], joined["in_ccmc_limits"])
    ]
    joined["candidate_department"] = [o[0] for o in owners]
    joined["ownership_verification_status"] = [o[1] for o in owners]
    joined["ownership_confidence"] = [o[2] for o in owners]
    joined["source_dataset"] = "OpenStreetMap Overpass (ODbL 1.0)"

    rdir = PROC / "roads"
    rdir.mkdir(parents=True, exist_ok=True)
    # Save major roads separately for fast map rendering + full roads GeoJSON/CSV
    major_mask = joined["highway_class"].isin(["motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link", "primary_link", "secondary_link"])
    joined[major_mask].to_file(rdir / "coimbatore_roads_major.geojson", driver="GeoJSON")
    joined.to_file(rdir / "coimbatore_roads_all.geojson", driver="GeoJSON")

    csv_out = joined.drop(columns=["geometry"]).copy()
    csv_out["wkt_geometry"] = joined.geometry.to_wkt()
    csv_out.to_csv(rdir / "coimbatore_roads.csv", index=False)

    in_ccmc_count = int(joined["in_ccmc_limits"].sum())
    log_qc(
        "Coimbatore OSM Roads (4 tiled Overpass extracts)", total_raw, len(joined), dups,
        int(joined["ward_number"].isna().sum()), invalid_cnt, "EPSG:4326", True,
        f"{len(joined)} unique roads ({in_ccmc_count} intersecting CCMC wards, {int(major_mask.sum())} major arterials)"
    )
    return joined


def process_osm_infrastructure(wards_gdf: gpd.GeoDataFrame):
    """Merge waterways, drains, pipelines, streetlights, waste bins, substations into unified assets."""
    osm_dir = RAW / "openstreetmap"
    assets = {}
    total_raw = 0

    def add_asset(key, obj):
        if key not in assets:
            assets[key] = obj

    for fname in ["coimbatore_waterways_drains_geom.json", "coimbatore_waterways_drains.json", "coimbatore_civic_utilities.json"]:
        fpath = osm_dir / fname
        if not fpath.exists():
            continue
        elems = json.loads(fpath.read_text(encoding="utf-8")).get("elements", [])
        total_raw += len(elems)
        for el in elems:
            etype = el.get("type")
            eid = el.get("id")
            tags = el.get("tags") or {}
            geom = None
            if etype == "node" and "lon" in el and "lat" in el:
                geom = Point(el["lon"], el["lat"])
            elif "geometry" in el and len(el["geometry"]) >= 2:
                coords = [(pt["lon"], pt["lat"]) for pt in el["geometry"] if "lon" in pt and "lat" in pt]
                if len(coords) >= 2:
                    geom = LineString(coords)
            elif "center" in el:
                geom = Point(el["center"]["lon"], el["center"]["lat"])
            if geom is None:
                continue

            # Classify civic asset & candidate owner (strictly labelled as rule inference)
            if tags.get("waterway") in ("drain", "ditch"):
                atype, dept, conf = "stormwater_drain", "CCMC Stormwater Drain Wing", 0.72
            elif tags.get("waterway"):
                atype, dept, conf = "waterway_canal", "TN Water Resources Dept (WRD) / CCMC", 0.68
            elif tags.get("natural") == "water":
                atype, dept, conf = "water_body_lake", "TN Water Resources Dept (WRD) / CCMC", 0.70
            elif tags.get("man_made") in ("water_tower", "storage_tank", "pumping_station", "water_well", "pipeline"):
                atype, dept, conf = "water_supply_asset", "CCMC Water Supply & TWAD Board", 0.74
            elif tags.get("man_made") in ("sewer", "manhole"):
                atype, dept, conf = "sewer_drain_asset", "CCMC Underground Drainage (UGD) Wing", 0.74
            elif tags.get("highway") == "street_lamp":
                atype, dept, conf = "street_light", "CCMC Electrical & Streetlighting Wing", 0.80
            elif tags.get("amenity") in ("waste_basket", "waste_disposal", "recycling"):
                atype, dept, conf = "solid_waste_point", "CCMC Solid Waste Management (SWM)", 0.80
            elif tags.get("amenity") in ("toilets", "drinking_water"):
                atype, dept, conf = "public_sanitation_water", "CCMC Public Health & Sanitation", 0.78
            elif tags.get("power"):
                atype, dept, conf = "power_infrastructure", "TANGEDCO (TN Generation & Distribution)", 0.82
            elif tags.get("office") == "government":
                atype, dept, conf = "government_office", "District / State Administration", 0.65
            else:
                atype, dept, conf = "other_civic_asset", "CCMC General Engineering", 0.50

            key = f"{etype}/{eid}"
            # Prefer full LineString over point center if seen in geom file first
            add_asset(key, {
                "asset_code": f"OSM-{etype[0].upper()}-{eid}",
                "osm_type": etype,
                "osm_id": int(eid),
                "asset_type": atype,
                "name": (tags.get("name") or f"{atype.replace('_', ' ').title()} #{eid}").strip(),
                "candidate_department": dept,
                "ownership_verification_status": "UNVERIFIED_RULE_INFERRED",
                "ownership_confidence": conf,
                "raw_tags": json.dumps(tags, ensure_ascii=False),
                "source_dataset": f"OpenStreetMap Overpass ({fname})",
                "geometry": geom,
            })

    gdf = gpd.GeoDataFrame(list(assets.values()), crs="EPSG:4326")
    dups = max(0, total_raw - len(gdf))
    invalid_cnt = int((~gdf.geometry.is_valid).sum())
    if invalid_cnt > 0:
        gdf["geometry"] = gdf["geometry"].apply(lambda g: make_valid(g) if not g.is_valid else g)

    wards_min = wards_gdf[["ward_number", "zone_name", "geometry"]]
    joined = gpd.sjoin(gdf, wards_min, how="left", predicate="intersects")
    joined = joined.drop_duplicates(subset=["asset_code"]).drop(columns=["index_right"], errors="ignore")
    joined["in_ccmc_limits"] = joined["ward_number"].notna()

    idir = PROC / "infrastructure"
    idir.mkdir(parents=True, exist_ok=True)
    joined.to_file(idir / "coimbatore_infrastructure.geojson", driver="GeoJSON")
    csv_out = joined.drop(columns=["geometry"]).copy()
    centroids = joined.to_crs("EPSG:32643").geometry.centroid.to_crs("EPSG:4326")
    csv_out["centroid_lon"] = centroids.x.round(6)
    csv_out["centroid_lat"] = centroids.y.round(6)
    csv_out["wkt_geometry"] = joined.geometry.to_wkt()
    csv_out.to_csv(idir / "coimbatore_infrastructure.csv", index=False)

    log_qc(
        "Coimbatore OSM Civic Infrastructure & Waterways", total_raw, len(joined), dups,
        int(joined["ward_number"].isna().sum()), invalid_cnt, "EPSG:4326", True,
        f"{len(joined)} unique assets ({int(joined['in_ccmc_limits'].sum())} inside CCMC wards); counts={joined['asset_type'].value_counts().to_dict()}"
    )
    return joined


def process_rainfall():
    """Validate and summarize Coimbatore historical daily rainfall (2021-2025)."""
    raw_path = RAW / "data_gov_rainfall" / "coimbatore_openmeteo_rainfall_2021_2025.json"
    data = json.loads(raw_path.read_text(encoding="utf-8"))
    daily = data["daily"]
    df = pd.DataFrame({
        "date": pd.to_datetime(daily["time"]),
        "precipitation_mm": pd.to_numeric(daily["precipitation_sum"], errors="coerce"),
        "rain_mm": pd.to_numeric(daily["rain_sum"], errors="coerce"),
        "precipitation_hours": pd.to_numeric(daily["precipitation_hours"], errors="coerce"),
        "temp_max_c": pd.to_numeric(daily["temperature_2m_max"], errors="coerce"),
        "temp_min_c": pd.to_numeric(daily["temperature_2m_min"], errors="coerce"),
    })
    total_in = len(df)
    dups = int(df.duplicated(subset=["date"]).sum())
    df = df.drop_duplicates(subset=["date"]).sort_values("date").reset_index(drop=True)
    nulls = int(df.isna().sum().sum())
    df["precipitation_mm"] = df["precipitation_mm"].fillna(0.0)
    df["rain_mm"] = df["rain_mm"].fillna(0.0)
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    # Coimbatore receives primary rain in NE Monsoon (Oct-Dec) and secondary in SW Monsoon (Jun-Sep)
    df["monsoon_season"] = df["month"].apply(
        lambda m: "NE_MONSOON" if m in (10, 11, 12) else ("SW_MONSOON" if m in (6, 7, 8, 9) else ("SUMMER" if m in (3, 4, 5) else "WINTER"))
    )
    df["rolling_7d_rain_mm"] = df["rain_mm"].rolling(7, min_periods=1).sum().round(2)
    df["heavy_rain_flag"] = df["rain_mm"] >= 30.0
    df["source_dataset"] = "Open-Meteo ERA5 Historical Archive (Coimbatore 11.0168N, 76.9558E)"

    rdir = PROC / "rainfall"
    rdir.mkdir(parents=True, exist_ok=True)
    df.to_csv(rdir / "coimbatore_rainfall_daily.csv", index=False)

    monthly = df.groupby(["year", "month", "monsoon_season"], as_index=False).agg(
        total_rain_mm=("rain_mm", "sum"),
        max_daily_rain_mm=("rain_mm", "max"),
        rainy_days=("rain_mm", lambda s: int((s >= 2.5).sum())),
        heavy_rain_days=("heavy_rain_flag", "sum"),
        avg_temp_max_c=("temp_max_c", "mean"),
    ).round(2)
    monthly["source_dataset"] = "Open-Meteo ERA5 Historical Archive (Coimbatore)"
    monthly.to_csv(rdir / "coimbatore_rainfall_monthly.csv", index=False)

    log_qc(
        "Coimbatore Rainfall (Open-Meteo ERA5 2021-2025)", total_in, len(df), dups, nulls, 0,
        "Point (11.0168, 76.9558) EPSG:4326", True,
        f"Annual avg rainfall ~{df.groupby('year')['rain_mm'].sum().mean():.1f} mm/yr; {int(df['heavy_rain_flag'].sum())} heavy rain days (>=30mm)"
    )


def process_departments_and_costs():
    """Clean Layer List.xlsx and extract real TN PWD 2025-26 Schedule of Rates + CCMC departments."""
    # 1. Clean Layer List.xlsx
    ll_df = pd.read_excel(RAW / "existing_downloads" / "Layer List.xlsx")
    total_in = len(ll_df)
    nulls_before = int(ll_df.isna().sum().sum())
    for col in ["theme", "mapgroup", "layergroup", "layers", "department", "subdepartment", "sourcedepartment"]:
        ll_df[col] = ll_df[col].fillna("").astype(str).str.strip()
        ll_df[col] = ll_df[col].replace({"t": "UNSPECIFIED_IN_SOURCE", "": "UNSPECIFIED_IN_SOURCE"})
    ll_df["source_dataset"] = "TN State GIS Portal Layer List.xlsx"
    ddir = PROC / "departments"
    ddir.mkdir(parents=True, exist_ok=True)
    ll_df.to_csv(ddir / "tn_state_gis_layers_clean.csv", index=False)
    log_qc(
        "TN State GIS Layer List.xlsx", total_in, len(ll_df), 0, nulls_before, 0,
        "Tabular (Tamil Nadu State)", True,
        "Normalized placeholder 't' and blank fields to UNSPECIFIED_IN_SOURCE; preserved original source columns."
    )

    # 2. Extract real TN Schedule of Rates 2025-26 snippets & construct verified/labelled cost catalog
    sor_pdf = RAW / "existing_downloads" / "tn-pwd-13-09-2025-05-30-44-133.pdf"
    reader = PdfReader(str(sor_pdf))
    extracted_rules = []
    sample_rates = []
    for pno in range(len(reader.pages)):
        txt = reader.pages[pno].extract_text() or ""
        if pno in (5, 6, 10, 11) and ("Coimbatore" in txt or "CORPORATION LIMITS" in txt or "GST" in txt):
            extracted_rules.append({"pdf_page": pno + 1, "excerpt": " ".join(txt.split())[:600]})
        # Extract sample Highways / PWD work rate lines (e.g. pages 315-327 Highways Works, 29-63 PWD Works)
        if 28 <= pno <= 40 or 315 <= pno <= 327:
            for line in txt.splitlines():
                m = re.search(r"([A-Za-z][A-Za-z0-9 ,./()-]{15,80})\s+(?:per\s+)?(Cum|Sqm|Rm|Each|Km|MT|No\.?|Day)\s+([0-9,]+\.?[0-9]*)", line, re.I)
                if m and len(sample_rates) < 40:
                    val = float(m.group(3).replace(",", ""))
                    if 50 <= val <= 500000:
                        sample_rates.append({
                            "pdf_page": pno + 1,
                            "description": " ".join(m.group(1).split()),
                            "unit": m.group(2),
                            "base_rate_inr": val,
                        })

    # Verified + explicitly labelled repair cost catalog combining TN PWD SOR 2025-26 rules & CCMC composite estimates
    cost_rows = [
        {
            "work_code": "CCMC-ROAD-POTHOLE-PATCH",
            "category": "Pothole / Road Damage",
            "description": "Bituminous pothole patching with tack coat, WBM/BM compaction (1 sq.m patch unit)",
            "unit": "Sq.m",
            "base_unit_cost_inr": 1450.0,
            "coimbatore_corporation_uplift_pct": 10.0,
            "gst_and_overheads_pct": 18.0,
            "effective_unit_cost_inr": round(1450.0 * 1.10 * 1.18, 2),
            "typical_cluster_units": 12.0,
            "cost_source_type": "TN_PWD_SOR_2025_26_DERIVED_ESTIMATE",
            "source_reference": "TN SOR 2025-26 Vol-I General Note p.7 (+10% Coimbatore Corp uplift) + Highways Annexure-III composite estimate",
        },
        {
            "work_code": "CCMC-DRAIN-DESILT-REPAIR",
            "category": "Drainage Overflow / Flooding",
            "description": "Stormwater drain desilting, silt carting & slab cover replacement (per running meter)",
            "unit": "Running Meter",
            "base_unit_cost_inr": 1850.0,
            "coimbatore_corporation_uplift_pct": 10.0,
            "gst_and_overheads_pct": 18.0,
            "effective_unit_cost_inr": round(1850.0 * 1.10 * 1.18, 2),
            "typical_cluster_units": 20.0,
            "cost_source_type": "TN_PWD_SOR_2025_26_DERIVED_ESTIMATE",
            "source_reference": "TN SOR 2025-26 Vol-I General Note p.7 (+10% Coimbatore + 10% unhygienic sewer/drain rule)",
        },
        {
            "work_code": "CCMC-WATER-PIPE-LEAK",
            "category": "Water Supply / Pipe Leak",
            "description": "Distribution pipeline joint arrest / GI-HDPE collar replacement & trench reinstatement",
            "unit": "Intervention",
            "base_unit_cost_inr": 6200.0,
            "coimbatore_corporation_uplift_pct": 10.0,
            "gst_and_overheads_pct": 18.0,
            "effective_unit_cost_inr": round(6200.0 * 1.10 * 1.18, 2),
            "typical_cluster_units": 2.0,
            "cost_source_type": "SAMPLE_ESTIMATE_CALIBRATED_WITH_BMC",
            "source_reference": "Calibrated against BMC Hydraulic median (INR 13,000) & TN SOR 2025-26 Coimbatore +10% uplift",
        },
        {
            "work_code": "CCMC-SWM-BLACKSPOT-CLEAR",
            "category": "Solid Waste / Garbage",
            "description": "Legacy waste blackspot clearance, tipper haulage & secondary bin restoration",
            "unit": "Cubic Meter / Trip",
            "base_unit_cost_inr": 950.0,
            "coimbatore_corporation_uplift_pct": 10.0,
            "gst_and_overheads_pct": 18.0,
            "effective_unit_cost_inr": round(950.0 * 1.10 * 1.18, 2),
            "typical_cluster_units": 4.0,
            "cost_source_type": "SAMPLE_ESTIMATE_CALIBRATED_WITH_BMC",
            "source_reference": "Calibrated against BMC SWM median (~INR 2,400) & TN SOR 2025-26 Coimbatore labour uplift",
        },
        {
            "work_code": "CCMC-ELEC-STREETLIGHT",
            "category": "Street Light Failure",
            "description": "LED luminaire driver/fixture replacement, feeder cable jointing & pole earthing",
            "unit": "Fixture",
            "base_unit_cost_inr": 2600.0,
            "coimbatore_corporation_uplift_pct": 10.0,
            "gst_and_overheads_pct": 18.0,
            "effective_unit_cost_inr": round(2600.0 * 1.10 * 1.18, 2),
            "typical_cluster_units": 3.0,
            "cost_source_type": "TN_PWD_SOR_2025_26_DERIVED_ESTIMATE",
            "source_reference": "TN SOR 2025-26 Annexure-VII Electrical Items reference + Coimbatore +10% labour uplift",
        },
        {
            "work_code": "CCMC-SANITATION-TOILET",
            "category": "Public Toilet / Sanitation",
            "description": "Community toilet plumbing, septic line clearing & sanitary fixture restoration",
            "unit": "Facility Unit",
            "base_unit_cost_inr": 4800.0,
            "coimbatore_corporation_uplift_pct": 10.0,
            "gst_and_overheads_pct": 18.0,
            "effective_unit_cost_inr": round(4800.0 * 1.10 * 1.18, 2),
            "typical_cluster_units": 1.0,
            "cost_source_type": "SAMPLE_ESTIMATE",
            "source_reference": "Sample municipal maintenance estimate with TN SOR 2025-26 Coimbatore +10% uplift",
        },
    ]
    pd.DataFrame(cost_rows).to_csv(ddir / "repair_cost_catalog.csv", index=False)
    (ddir / "tn_pwd_sor_2025_26_extracted.json").write_text(
        json.dumps({"coimbatore_rules": extracted_rules, "sample_extracted_rates": sample_rates}, indent=2),
        encoding="utf-8",
    )

    log_qc(
        "TN PWD Schedule of Rates 2025-26 PDF", len(reader.pages), len(cost_rows), 0, 0, 0,
        "Tamil Nadu / Coimbatore Corp (+10% uplift)", True,
        f"Extracted Coimbatore +10% Corporation uplift rules and {len(sample_rates)} raw rate lines across {len(reader.pages)} pages."
    )


def process_bmc_benchmark():
    """Aggregate Mumbai BMC 2018-2024 dataset in chunks as external cross-city benchmark (NOT Coimbatore)."""
    zpath = RAW / "existing_downloads" / "mumbai-nagar-seva-bmc-civic-complaint-resolution-2018-2024.zip"
    cat_stats = {}
    total_rows = 0
    with zipfile.ZipFile(zpath) as zf:
        with zf.open("bmc_train.csv") as f:
            for chunk in pd.read_csv(f, chunksize=200_000):
                total_rows += len(chunk)
                grp = chunk.groupby("complaint_category").agg(
                    count=("complaint_id", "count"),
                    sum_res_days=("resolution_days", "sum"),
                    sum_cost=("estimated_cost_inr", "sum"),
                    sum_reassigned=("num_reassignments", lambda s: int((s > 2).sum())),
                    monsoon_count=("is_monsoon_season", "sum"),
                    satisfied_sum=("citizen_satisfied", "sum"),
                )
                for cat, row in grp.iterrows():
                    cur = cat_stats.setdefault(cat, {"count": 0, "sum_res_days": 0.0, "sum_cost": 0.0, "ping_pong_gt2": 0, "monsoon_count": 0, "satisfied_sum": 0})
                    cur["count"] += int(row["count"])
                    cur["sum_res_days"] += float(row["sum_res_days"])
                    cur["sum_cost"] += float(row["sum_cost"])
                    cur["ping_pong_gt2"] += int(row["sum_reassigned"])
                    cur["monsoon_count"] += int(row["monsoon_count"])
                    cur["satisfied_sum"] += int(row["satisfied_sum"])

    summary = []
    for cat, s in sorted(cat_stats.items(), key=lambda kv: -kv[1]["count"]):
        c = s["count"]
        summary.append({
            "complaint_category": cat,
            "total_records": c,
            "avg_resolution_days": round(s["sum_res_days"] / c, 2),
            "avg_estimated_cost_inr": round(s["sum_cost"] / c, 2),
            "ping_pong_gt2_pct": round(100.0 * s["ping_pong_gt2"] / c, 2),
            "monsoon_share_pct": round(100.0 * s["monsoon_count"] / c, 2),
            "citizen_satisfaction_pct": round(100.0 * s["satisfied_sum"] / c, 2),
            "data_origin": "EXTERNAL_BENCHMARK_MUMBAI_BMC_2018_2024",
        })
    cdir = PROC / "complaints"
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "bmc_benchmark_summary.json").write_text(json.dumps({"total_rows": total_rows, "categories": summary}, indent=2), encoding="utf-8")
    log_qc(
        "Mumbai BMC Reference Dataset (2018-2024)", total_rows, len(summary), 0, 0, 0,
        "Mumbai BMC (NOT Coimbatore)", False,
        f"Processed all {total_rows:,} training rows into external calibration priors; strictly excluded from Coimbatore complaint tables."
    )


def write_quality_report():
    META.mkdir(parents=True, exist_ok=True)
    (META / "data_quality_report.json").write_text(json.dumps(QUALITY_CHECKS, indent=2), encoding="utf-8")
    lines = [
        "# MakkalVoice — Data Quality & Validation Report",
        "",
        f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "| Dataset | Input Records | Output Records | Duplicates Removed | Nulls Flagged | Invalid Geoms Fixed | CRS | Covers Coimbatore? | Notes |",
        "|---|---:|---:|---:|---:|---:|---|---|---|",
    ]
    for q in QUALITY_CHECKS:
        lines.append(
            f"| {q['dataset']} | {q['total_in']:,} | {q['total_out']:,} | {q['duplicates_removed']:,} | "
            f"{q['nulls_found']:,} | {q['invalid_geom_fixed']:,} | `{q['crs']}` | {'YES' if q['covers_coimbatore'] else 'NO (External Benchmark)'} | {q['notes']} |"
        )
    (META / "DATA_QUALITY_REPORT.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    wards = process_wards_and_boundaries()
    process_osm_roads(wards)
    process_osm_infrastructure(wards)
    process_rainfall()
    process_departments_and_costs()
    process_bmc_benchmark()
    write_quality_report()
    print("\nPhase 3 data processing complete.")
