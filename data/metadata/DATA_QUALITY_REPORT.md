# MakkalVoice — Data Quality & Validation Report

**Generated:** 2026-12-03 13:03 UTC

| Dataset | Input Records | Output Records | Duplicates Removed | Nulls Flagged | Invalid Geoms Fixed | CRS | Covers Coimbatore? | Notes |
|---|---:|---:|---:|---:|---:|---|---|---|
| Coimbatore CCMC Wards (KML) | 100 | 100 | 0 | 0 | 0 | `EPSG:4326` | YES | 100 wards across 5 zones; total area 258.48 sq.km; bounds=[76.8577, 10.9144, 77.0629, 11.1055] |
| Coimbatore OSM Roads (4 tiled Overpass extracts) | 35,300 | 35,039 | 261 | 9,787 | 0 | `EPSG:4326` | YES | 35039 unique roads (25252 intersecting CCMC wards, 1507 major arterials) |
| Coimbatore OSM Civic Infrastructure & Waterways | 689 | 399 | 290 | 74 | 0 | `EPSG:4326` | YES | 399 unique assets (325 inside CCMC wards); counts={'waterway_canal': 143, 'water_body_lake': 105, 'stormwater_drain': 41, 'power_infrastructure': 33, 'public_sanitation_water': 22, 'water_supply_asset': 21, 'government_office': 20, 'street_light': 7, 'solid_waste_point': 6, 'sewer_drain_asset': 1} |
| Coimbatore Rainfall (Open-Meteo ERA5 2021-2025) | 1,826 | 1,826 | 0 | 0 | 0 | `Point (11.0168, 76.9558) EPSG:4326` | YES | Annual avg rainfall ~1320.2 mm/yr; 27 heavy rain days (>=30mm) |
| TN State GIS Layer List.xlsx | 365 | 365 | 0 | 94 | 0 | `Tabular (Tamil Nadu State)` | YES | Normalized placeholder 't' and blank fields to UNSPECIFIED_IN_SOURCE; preserved original source columns. |
| TN PWD Schedule of Rates 2025-26 PDF | 393 | 6 | 0 | 0 | 0 | `Tamil Nadu / Coimbatore Corp (+10% uplift)` | YES | Extracted Coimbatore +10% Corporation uplift rules and 33 raw rate lines across 393 pages. |
| Mumbai BMC Reference Dataset (2018-2024) | 960,000 | 13 | 0 | 0 | 0 | `Mumbai BMC (NOT Coimbatore)` | NO (External Benchmark) | Processed all 960,000 training rows into external calibration priors; strictly excluded from Coimbatore complaint tables. |