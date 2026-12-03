# MakkalVoice — Data Acquisition Report (`data/DATA_ACQUISITION_REPORT.md`)

**Generated:** 2026-12-03 12:59 UTC  
**Coimbatore Query Bounding Box:** South `10.91`, West `76.855`, North `11.11`, East `77.065`

## Acquisition Summary

| Source | Status | Bytes Saved | Licence / Authority | Target Path | Notes |
|---|---|---:|---|---|---|
| OpenStreetMap Overpass (Major Roads) | `DOWNLOADED` | 2,097,463 | ODbL 1.0 | `data/raw/openstreetmap/coimbatore_roads_major.json` | 1,515 major arterial ways (`out geom`) via `overpass.kumi.systems` |
| OpenStreetMap Overpass (NW Local Roads) | `DOWNLOADED` | 5,354,553 | ODbL 1.0 | `data/raw/openstreetmap/coimbatore_roads_local_nw.json` | 9,989 residential/local ways in NW tile |
| OpenStreetMap Overpass (NE Local Roads) | `DOWNLOADED` | 5,412,433 | ODbL 1.0 | `data/raw/openstreetmap/coimbatore_roads_local_ne.json` | 10,240 residential/local ways in NE tile via `maps.mail.ru` |
| OpenStreetMap Overpass (South Local Roads) | `DOWNLOADED` | 7,496,461 | ODbL 1.0 | `data/raw/openstreetmap/coimbatore_roads_local_south.json` | 13,556 residential/local ways in South tile |
| OpenStreetMap Overpass (Waterways & Drains Geom) | `DOWNLOADED` | 661,259 | ODbL 1.0 | `data/raw/openstreetmap/coimbatore_waterways_drains_geom.json` | 290 waterways, drains, pipelines & water bodies with full geometry |
| OpenStreetMap Overpass (Water Assets Center) | `DOWNLOADED` | 212,459 | ODbL 1.0 | `data/raw/openstreetmap/coimbatore_waterways_drains.json` | 311 water towers, pumping stations & water bodies |
| OpenStreetMap Overpass (Civic Utilities) | `DOWNLOADED` | 22,216 | ODbL 1.0 | `data/raw/openstreetmap/coimbatore_civic_utilities.json` | 88 streetlights, waste points, substations & govt offices |
| TN MAWS Policy Note 2025-26 | `DOWNLOADED` | 5,896,754 | Govt of Tamil Nadu Public Document | `data/raw/state_gis/maws_e_pn_2025_26.pdf` | 545-page official TN Municipal Administration & Water Supply Policy Note (78 Coimbatore mentions) |
| Open-Meteo Historical Archive (Coimbatore) | `DOWNLOADED` | 68,785 | CC BY 4.0 (ERA5/Open-Meteo) | `data/raw/data_gov_rainfall/coimbatore_openmeteo_rainfall_2021_2025.json` | 1,826 daily rainfall & weather observations (2021–2025) at `(11.0168, 76.9558)` |
| Mendeley Data API (`zndzygc3p3/2`) | `DOWNLOADED` | 3,683,138 | CC BY 4.0 (Mendeley) | `data/raw/existing_downloads/mendeley_zndzygc3p3/dataset_metadata.json` | Full manifest of 4,938 files + 32 downloaded sample images across 4 classes in `samples/` |
| Copernicus Sentinel-2 OData Catalog | `DOWNLOADED` | 17,334 | Copernicus Open Access | `data/raw/state_gis/copernicus_sentinel2_coimbatore_catalog.json` | 10 latest Sentinel-2 scene metadata records over Coimbatore; full `.SAFE` imagery download requires Copernicus OAuth2 token |
| TN State GIS Portal (`stategisportal.nic.in`) | `NETWORK_BLOCKED_OR_TIMEOUT` | 0 | Govt of Tamil Nadu / NIC | `-` | Self-signed SSL chain / portal timeout; 365-layer catalog already preserved in `Layer List.xlsx` |
| IMD Station API (`mausam.imd.gov.in`) | `REQUIRES_AUTH_OR_WHITELIST` | 58,835 | India Meteorological Department | `data/raw/imd/imd_api_reference.html` | HTTP 401 (`Your IP/Domain needs to be whitelisted`); API docs saved in `imd_api_reference.html` |
| OpenCity CKAN (`data.opencity.in`) | `FAILED_HTTP_403` | 0 | Open Data | `-` | Automated API requests returned HTTP 403 |
| data.gov.in Catalog & Search | `PROBED_HTTP_200` | 2,277,550 | NDSAP / Govt of India | `data/raw/data_gov_rainfall/` & `data/raw/data_gov/` | HTML catalog pages fetched; programmatic OGD API requires registered `api-key` |
| DARPG CPGRAMS Dashboard (`pgportal.gov.in`) | `PROBED_HTTP_200` | 132,254 | Govt of India (DARPG) | `data/raw/data_gov/darpg_dashboard_probe.html` | Interactive SPA dashboard without documented unauthenticated bulk JSON API |

## Sources Requiring Credentials, Whitelisting, or Manual Browser Download
1. **India Meteorological Department (`api.imd.gov.in` / `mausam.imd.gov.in`):** Live station APIs require IP whitelisting and registered IMD API credentials. Supplemented with real historical Coimbatore daily precipitation records (2021–2025) from Open-Meteo ERA5 Archive (`CC BY 4.0`).
2. **Open Government Data India (`data.gov.in`):** Programmatic API access requires a registered user `api-key`; web catalog downloads use dynamic/session pages.
3. **TN State GIS Portal (`stategisportal.nic.in`):** Interactive portal requires authenticated/browser viewer session and valid NIC CA trust for raw vector layers; official 365-layer catalog (`Layer List.xlsx`) is already present in pre-existing downloads.
4. **OpenCity (`data.opencity.in`):** Returned HTTP 403 to automated CKAN API calls (requires browser access / manual download).
5. **Copernicus Data Space (`dataspace.copernicus.eu`):** Public OData metadata search over Coimbatore succeeded without credentials; downloading multi-GB Sentinel-2 `.SAFE` imagery requires an OAuth2 bearer token.
6. **DARPG CPGRAMS Dashboard (`pgportal.gov.in/darpgdashboard`):** Web dashboard relies on client-side rendered frames without a documented unauthenticated bulk JSON API.
7. **Kaggle Datasets (`kaggle.com/datasets`) & Roboflow Universe (`universe.roboflow.com`):** Kaggle dataset downloads require Kaggle account API credentials; Roboflow Universe returned HTTP 403 to automated bulk scraping requests. Neither source was bypassed.

## Civic Vision Dataset Acquisition & CLIP Classifier Training (December 2026 Update)
Executed via `scripts/download_civic_training_datasets.py` and `scripts/train_civic_vision_model.py`:

| Source | Status | Records Saved | Notes |
|---|---|---:|---|
| RDD2020 Road Damage Detector (`sekilab/RoadDamageDetector` -> Mendeley `5ty2wb6gvg`) | `DOWNLOADED` | 80 India images | Real Indian road damage photos (`India_*.jpg`) streamed from `train.tar.gz` plus repo docs (`crackLabelMap.txt`, `README.md`) |
| `Sshanu/civic_issue_dataset` (GitHub) | `PARTIAL_MANIFESTS_ONLY` | 6 files | `pothole_coco.json`, `garbage_coco.json`, `road_coco.json`, `new_images_coco.json`, `README.md`, `LICENSE`; upstream Google Drive archive returned HTTP 404 |
| Zenodo Garbage Dataset (`zenodo.org/records/5565193`) | `DOWNLOADED` | 1 ZIP + XML/CSV | Annotation XML/CSV files saved under `data/raw/civic_datasets/zenodo_garbage_5565193/` |
| Mendeley Civic & Road Dataset (`zndzygc3p3`) | `PRESERVED_EXISTING` | 32 sample images | Combined with Wikimedia & RDD2020 for training |
| Wikimedia Commons API (`commons.wikimedia.org/w/api.php`) | `DOWNLOADED` | 116 images | CC-licensed photos across 11 civic issue/clean buckets (`pothole`, `road_clean`, `garbage_dump`, `streetlight_issue`, `streetlight_working`, `drainage_flooding`, `drainage_clean`, `water_leak`, `water_clean`, `sanitation_issue`, `sanitation_clean`) |
| Trained Vision Model (`backend/models/civic_vision_classifier.joblib`) | `TRAINED` | 226 samples (512-d CLIP) | `LogisticRegression` on CLIP ViT-B/32 embeddings: 84.21% holdout domain accuracy (0.8176 macro-F1; 0.8096 ± 0.0463 5-fold CV) and 83.63% 5-fold CV resolved-state accuracy |
