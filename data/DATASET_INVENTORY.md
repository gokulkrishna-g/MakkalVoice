# MakkalVoice — Dataset Inventory (`data/DATASET_INVENTORY.md`)

**Generated:** 2026-12-03 (Phase 1 Workspace Audit)  
**Pilot City:** Coimbatore City Municipal Corporation (CCMC), Tamil Nadu, India  
**Preservation Policy:** All 11 pre-existing files in the workspace root (`C:\Users\PAVATHARANI\Downloads\MakkalVoice\`) are preserved intact and unmodified. Non-multi-GB files have been copied into `data/raw/existing_downloads/`; the three multi-GB image zip files remain preserved in the workspace root (to avoid duplicating 4.47 GB on disk) and are referenced directly during Phase 3 extraction.

---

## 1. Summary Table of Existing Datasets

| # | Filename | Format | Size (bytes) | Geographic Scope | Usability & Role in MakkalVoice | Data Quality Status |
|---|---|---|---:|---|---|---|
| 1 | `3111f6d4-f8db-44c2-a608-61c975e9b744.kml` | KML 2.2 | 889,095 | **Coimbatore City Municipal Corporation (CCMC)** (`76.8577°–77.0629°E`, `10.9144°–11.1055°N`) | **Core GIS boundary layer**: 100 official CCMC ward polygons across 5 zones (20 wards each) | **High** — `EPSG:4326`, 0 invalid geometries, 100/100 unique ward codes |
| 2 | `Layer List.xlsx` | Excel (`.xlsx`) | 132,153 | **Tamil Nadu State** (TN State GIS Portal catalog) | **Ownership Intelligence catalog**: 365 GIS layer-to-department mappings across 15 themes & 63 department names | **Good** — 1 blank department, 8 placeholder `"t"` entries, 37 null `layergroup` |
| 3 | `tn-pwd-13-09-2025-05-30-44-133.pdf` | PDF 1.7 (digital text) | 1,940,602 | **Tamil Nadu State** (includes explicit **Coimbatore Corporation** +10% rule) | **Budget Priority Engine (Primary Cost Source)**: TN Govt 2025–2026 Schedule of Rates Vol-I (PWD, Highways, WRD) w.e.f. 22.07.2025 | **High** — 393 pages, native digital text extractable (`pypdf`) |
| 4 | `tn-pwd-13-09-2025-05-55-46-284.pdf` | PDF 1.7 (digital text + scanned cover) | 4,945,952 | **Tamil Nadu State** | **Budget Priority Engine (Rate Breakdown Reference)**: TN PWD Standard Data Book for Civil Works Vol-I | **Good** — 421 pages (pages 1–3 scanned covers; pages 4–421 digital text) |
| 5 | `tn-pwd-07-11-2024-19-52-45-051.pdf` | PDF 1.7 (scanned images) | 2,519,755 | Tamil Nadu PWD (archived document) | Historical/scanned TN PWD document (requires OCR for text extraction) | **Limited** — 91 scanned image pages, 0 embedded text fonts |
| 6 | `tn-pwd-07-11-2024-19-57-12-476.pdf` | PDF 1.4 (scanned images) | 772,150 | Tamil Nadu PWD (archived document) | Historical/scanned TN PWD document (requires OCR) | **Limited** — 8 scanned image pages, 0 embedded text fonts |
| 7 | `tn-pwd-13-09-2025-05-49-55-418.pdf` | PDF 1.4 (scanned images) | 1,580,620 | Tamil Nadu PWD (archived document) | Historical/scanned TN PWD document (requires OCR) | **Limited** — 3 scanned image pages, 0 embedded text fonts |
| 8 | `mumbai-nagar-seva-bmc-civic-complaint-resolution-2018-2024.zip` | ZIP (4 CSVs) | 42,492,683 | **Mumbai (BMC)** — *NOT Coimbatore* | **Benchmark / ML calibration dataset**: 1.2M total rows (`960k` train + `240k` test) for resolution-time, ping-pong reassignment, monsoon & cost calibration | **High (Schema)** — strictly labelled as Mumbai BMC external reference data, never shown as Coimbatore reports |
| 9 | `Urban Civic Issues Image Dataset Potholes and Garb (2).zip` | Partial ZIP (stream-encoded) | 3,336,044,544 | Generic Urban Civic Issues (Mendeley `zndzygc3p3/2`) | **Image verification & duplicate/pothole-garbage sample source**: 1,812 recoverable images (`garbage/no`: 1,259, `garbage/yes`: 553) via `bsdtar` streaming | **Partial/Truncated ZIP** — missing End-of-Central-Directory (EOCD) record; stream stops before `potholes/` entries |
| 10 | `Urban Civic Issues Image Dataset Potholes and Garb.zip` | Partial ZIP (stream-encoded) | 1,119,879,168 | Generic Urban Civic Issues (Mendeley `zndzygc3p3/2`) | Earlier partial download of same archive (1,401 recoverable entries: `garbage/no`: 1,259, `garbage/yes`: 142) | **Partial/Truncated ZIP** — subset of `(2).zip` |
| 11 | `Urban Civic Issues Image Dataset Potholes and Garb (1).zip` | Partial ZIP (stream-encoded) | 19,529,728 | Generic Urban Civic Issues (Mendeley `zndzygc3p3/2`) | Earliest partial download of same archive (123 recoverable entries: `garbage/no`: 123) | **Partial/Truncated ZIP** — subset of `(2).zip` |

---

## 2. Detailed File & Schema Inspection

### 2.1 `3111f6d4-f8db-44c2-a608-61c975e9b744.kml` (Coimbatore Ward Boundaries)
- **Driver / CRS:** KML (`EPSG:4326`, WGS84)
- **Feature Count:** 100 Placemarks (`MultiGeometry`/`Polygon`)
- **Geographic Bounding Box:** Longitude `76.857656` to `77.062892`, Latitude `10.914371` to `11.105467` (exact Coimbatore City Municipal Corporation extent)
- **Zones (5 zones × 20 wards each = 100 wards):**
  - `Central Zone`: 20
  - `East Zone`: 20
  - `North Zone`: 20
  - `South Zone`: 20
  - `West Zone`: 20
- **Key Non-Null Schema Columns:**
  - `objectid` (float, 0 nulls)
  - `townname` (`"Coimbatore"`, 0 nulls)
  - `towncensuscode2011` (`"803984"`, 0 nulls)
  - `town_lgd_code` (`252653.0`, 0 nulls)
  - `ward_lgd_code` (float, 100 unique values, 0 nulls)
  - `ward_lgd_name` (string ward number `"1"`–`"100"`, 0 nulls)
  - `sourcewardcode` (string ward number, 100 unique values, 0 nulls)
  - `state` (`"Tamil Nadu"`, 0 nulls)
  - `zone` (string, 0 nulls)
  - `st_area(shape)` (float m², 0 nulls)
  - `st_length(shape)` (float m, 0 nulls)
  - `geometry` (0 invalid geometries)
- **Sparse/Empty KML Boilerplate Columns:** `id`, `Name`, `description`, `timestamp`, `begin`, `end`, `altitudeMode`, `drawOrder`, `icon`, `id2`, `sourcewardname` (all 100 nulls).

### 2.2 `Layer List.xlsx` (TN State GIS Layer & Department Catalog)
- **Sheet:** `Sheet1`, 365 data rows × 8 columns
- **Columns:** `#`, `theme`, `mapgroup`, `layergroup`, `layers`, `department`, `subdepartment`, `sourcedepartment`
- **Themes (15 unique):** `Infrastructure` (147), `Boundary` (73), `GLV Revision : TPRU` (34), `Land Information` (28), `Water Bodies` (14), `Department Specific Layers` (13), `Natural` (11), `Analysis` (10), `PM Gati Sakthi` (9), `Misc` (8), `t` (7), `Emergency Facilities` (4), `Habitation` (3), `Government Office/Facilities` (2), `land records` (2).
- **Relevant Civic Ownership Layers Identified:**
  - Roads: `National Highways`, `State Highways`, `Major District Roads`, `Other District Roads`, `All Roads` (`Highways and Minor Ports Department`); `Village Roads`, `Rural Roads` (`Rural Development and Panchayat Raj Department`); `Roads` (`DMA` / `PM Gati Sakthi`).
  - Water & Drainage: `Drainage`, `Rain Gauge`, `MicroWatersheds` (`Water Resource Departments`); `Underground Drainage`, `Water Pipeline`, `Water Flow Direction` (`DMA`); `Sewerage pumping station` (`MAWS`); `Flood Innundation Area` (`Revenue`).
  - Coimbatore-specific entry: `Coimbatore defence boundary` (`Defence`).
- **Quality Issues:** 1 null `department`, 8 `"t"` placeholder `department` values, 7 `"t"` theme rows, 37 null `layergroup`, 21 null `subdepartment`, 35 null `sourcedepartment`. Must be cleaned/normalized in Phase 3.

### 2.3 `tn-pwd-*.pdf` (Tamil Nadu Schedule of Rates & Standard Data Book)
- **`tn-pwd-13-09-2025-05-30-44-133.pdf`** (393 pages, digital text):
  - **Title:** *Government of Tamil Nadu — Schedule of Rates for the Year 2025–2026 (w.e.f. 22.07.2025), Basic Rates (Excluding GST & Other Taxes), Volume I* covering **PWD, Highways Department, and Water Resources Department** (with Volume II/III references for TANTRANSCO, TANGEDCO, TWAD, CMWSSB, TNUHDB, Forests, HR&CE, Horticulture).
  - **Coimbatore-Specific Rule (Page 7 / General Note):** Explicitly grants **+10% extra** on Labour, Rate of Work (human labour), and Head Load for **Coimbatore Corporation limits**, plus **+10%** for sewer works under unhygienic conditions, and standard overheads (2% documentation, 2% environmental, 1% hand tools, 2.5% jigs/supports, 15% hidden labour for rain/inflow).
- **`tn-pwd-13-09-2025-05-55-46-284.pdf`** (421 pages, digital text from page 4 onward):
  - **Title:** *Standard Data Book for Civil Works, Volume I (Public Works Department)* — standard item labour/material composition coefficients (mortar, earthwork, PCC, etc.).
- **Scanned PDFs (`07-11-2024-19-52-45-051.pdf`, `07-11-2024-19-57-12-476.pdf`, `13-09-2025-05-49-55-418.pdf`):** Image-only PDFs (91, 8, and 3 pages respectively); cannot extract text without OCR.

### 2.4 `mumbai-nagar-seva-bmc-civic-complaint-resolution-2018-2024.zip`
- **Entries:**
  - `bmc_data_dictionary.csv` (1,959 bytes, 35 feature definitions)
  - `bmc_train.csv` (226,782,373 bytes; 960,000 rows + header)
  - `bmc_test.csv` (56,209,974 bytes; 240,000 rows + header)
  - `bmc_sample_submission.csv` (4,080,031 bytes; 240,000 rows + header)
- **Geographic Scope:** Mumbai Municipal Corporation (BMC wards `A`–`T`, zones `City`, `Eastern`, `Western`), 2018–2024.
- **Key Columns Useful for Cross-City Modeling & Analytics Calibration:**
  - `complaint_category` (13 categories: `Pothole / Road Damage`, `Water Supply Disruption`, `Solid Waste / Garbage`, `Drainage Overflow / Flooding`, `Street Light Failure`, etc.)
  - `department_assigned`, `is_monsoon_season`, `severity`, `resolution_days`, `num_reassignments` (0–5), `complaint_status` (`Resolved`, `In Progress`, `Closed Without Resolution`, `Escalated`, `Reopened`), `estimated_cost_inr` (sample 50k stats: min ₹500, median ₹6,600, mean ₹10,921, p75 ₹14,000, max ₹260,400), `infrastructure_age_years`, `months_since_last_maintained`, `citizen_satisfied`.
- **Policy:** Strictly tagged as `EXTERNAL_BENCHMARK_MUMBAI_BMC` in processed metadata; never displayed as Coimbatore citizen complaints.

### 2.5 `Urban Civic Issues Image Dataset Potholes and Garb*.zip`
- **Format Note:** All three archives share the same starting local ZIP header (`PK\x03\x04`, DEFLATE with data descriptor flag `0x0808`), indicating three download attempts of the Mendeley dataset (`https://data.mendeley.com/datasets/zndzygc3p3/2`).
- **Corruption / Completeness:** All three are truncated before the ZIP Central Directory (`End of Central Directory record could not be found`).
- **Recoverable Content via `bsdtar` (`tar.exe`):**
  - `(2).zip` (3.33 GB): **1,812 recoverable image files** (`garbage/no`: 1,259; `garbage/yes`: 553).
  - `.zip` (1.12 GB): 1,401 recoverable image files (`garbage/no`: 1,259; `garbage/yes`: 142).
  - `(1).zip` (19.5 MB): 123 recoverable image files (`garbage/no`: 123).
- **Gap:** `potholes/` class images were not reached before truncation in `(2).zip`. Phase 2 will inspect Mendeley Data API (`zndzygc3p3/2`) to retrieve pothole sample images directly if publicly accessible.
