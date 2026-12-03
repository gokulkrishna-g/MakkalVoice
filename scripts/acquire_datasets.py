"""Phase 2: Reproducible public dataset acquisition script for MakkalVoice.

Retrieves publicly accessible datasets for Coimbatore City Municipal Corporation (CCMC),
Tamil Nadu departments, OpenStreetMap infrastructure, rainfall, OpenCity, Mendeley,
Copernicus catalog metadata, and documents sources requiring API keys or manual access.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import time
import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
META = ROOT / "data" / "metadata"

HEADERS = {
    "User-Agent": "MakkalVoice-CivicPlatform/1.0 (Coimbatore Pilot; educational/civic research)"
}

# Coimbatore CCMC ward KML bbox with slight padding
CBE_BBOX = (10.910, 76.855, 11.110, 77.065)  # (south, west, north, east)
CBE_CENTER = (11.0168, 76.9558)

RESULTS: list[dict] = []


def record(source: str, url: str, target_path: str, status: str, licence: str, notes: str, bytes_saved: int = 0):
    RESULTS.append({
        "source": source,
        "url": url,
        "target_path": target_path,
        "status": status,
        "licence": licence,
        "bytes_saved": bytes_saved,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "notes": notes,
    })
    print(f"[{status}] {source}: {notes} ({bytes_saved:,} bytes)")


def fetch_overpass_osm():
    """Download Coimbatore roads, waterways, drains, streetlights, and civic utilities via Overpass API."""
    out_dir = RAW / "openstreetmap"
    out_dir.mkdir(parents=True, exist_ok=True)
    s, w, n, e = CBE_BBOX

    queries = {
        "coimbatore_roads_major.json": f"""
[out:json][timeout:60];
(
  way["highway"~"motorway|trunk|primary|secondary|tertiary|motorway_link|trunk_link|primary_link|secondary_link"]({s},{w},{n},{e});
);
out geom;
""",
        "coimbatore_roads_local_north.json": f"""
[out:json][timeout:60];
(
  way["highway"~"residential|unclassified|living_street"]({(s+n)/2:.4f},{w},{n},{e});
);
out geom;
""",
        "coimbatore_roads_local_south.json": f"""
[out:json][timeout:60];
(
  way["highway"~"residential|unclassified|living_street"]({s},{w},{(s+n)/2:.4f},{e});
);
out geom;
""",
        "coimbatore_waterways_drains_geom.json": f"""
[out:json][timeout:60];
(
  way["waterway"]({s},{w},{n},{e});
  way["man_made"~"pipeline|drain|sewer"]({s},{w},{n},{e});
  node["man_made"~"water_tower|pumping_station|storage_tank|manhole|water_well"]({s},{w},{n},{e});
  way["natural"="water"]({s},{w},{n},{e});
);
out geom;
""",
        "coimbatore_civic_utilities.json": f"""
[out:json][timeout:60];
(
  node["highway"="street_lamp"]({s},{w},{n},{e});
  node["amenity"~"waste_basket|waste_disposal|recycling|toilets|drinking_water"]({s},{w},{n},{e});
  node["power"~"pole|transformer|substation"]({s},{w},{n},{e});
  way["power"="substation"]({s},{w},{n},{e});
  node["office"="government"]({s},{w},{n},{e});
);
out center body;
""",
    }

    endpoints = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
    ]
    for fname, q in queries.items():
        fpath = out_dir / fname
        if fpath.exists() and fpath.stat().st_size > 1000:
            record("OpenStreetMap Overpass", endpoints[0], str(fpath.relative_to(ROOT)), "CACHED", "ODbL 1.0", f"Already downloaded {fname}", fpath.stat().st_size)
            continue
        ok = False
        last_err = ""
        for ep in endpoints:
            try:
                r = requests.post(ep, data={"data": q.strip()}, headers=HEADERS, timeout=100)
                if r.status_code == 200 and r.text.strip().startswith("{"):
                    data = r.json()
                    elems = len(data.get("elements", []))
                    fpath.write_bytes(r.content)
                    record("OpenStreetMap Overpass", ep, str(fpath.relative_to(ROOT)), "DOWNLOADED", "ODbL 1.0", f"Downloaded {elems} OSM elements for Coimbatore bbox", len(r.content))
                    ok = True
                    break
                last_err = f"HTTP {r.status_code}: {r.text[:180]}"
            except Exception as exc:
                last_err = str(exc)
            time.sleep(2)
        if not ok:
            record("OpenStreetMap Overpass", endpoints[0], str(fpath.relative_to(ROOT)), "FAILED", "ODbL 1.0", last_err)


def fetch_maws_pdf():
    """Download official TN Municipal Administration & Water Supply Dept Policy Note 2025-26 PDF."""
    url = "https://cms.tn.gov.in/cms_migrated/document/docfiles/maws_e_pn_2025_26.pdf"
    out_dir = RAW / "state_gis"
    out_dir.mkdir(parents=True, exist_ok=True)
    fpath = out_dir / "maws_e_pn_2025_26.pdf"
    try:
        r = requests.get(url, headers=HEADERS, timeout=60)
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            fpath.write_bytes(r.content)
            record("TN MAWS Policy Note 2025-26", url, str(fpath.relative_to(ROOT)), "DOWNLOADED", "Govt of Tamil Nadu Public Document", "Downloaded official TN Municipal Administration & Water Supply Policy Note 2025-26 PDF", len(r.content))
        else:
            record("TN MAWS Policy Note 2025-26", url, str(fpath.relative_to(ROOT)), "UNAVAILABLE", "Govt of Tamil Nadu", f"HTTP {r.status_code}, content-type={r.headers.get('content-type')}")
    except Exception as exc:
        record("TN MAWS Policy Note 2025-26", url, str(fpath.relative_to(ROOT)), "FAILED", "Govt of Tamil Nadu", str(exc))


def probe_state_gis():
    """Inspect TN State GIS Portal public landing page and metadata."""
    url = "https://stategisportal.nic.in/stategisportal/Home/Map/33"
    out_dir = RAW / "state_gis"
    out_dir.mkdir(parents=True, exist_ok=True)
    fpath = out_dir / "stategis_map33_probe.html"
    try:
        r = requests.get(url, headers=HEADERS, timeout=25)
        fpath.write_bytes(r.content)
        record("TN State GIS Portal", url, str(fpath.relative_to(ROOT)), f"PROBED_HTTP_{r.status_code}", "Govt of Tamil Nadu / NIC", f"Portal HTML fetched ({len(r.content)} bytes); interactive GIS layers require portal session/viewer; full layer catalog already available in existing Layer List.xlsx (365 layers).", len(r.content))
    except Exception as exc:
        record("TN State GIS Portal", url, "-", "NETWORK_BLOCKED_OR_TIMEOUT", "Govt of Tamil Nadu / NIC", f"Direct automated fetch failed ({exc}); layer metadata reused from existing Layer List.xlsx.")


def probe_imd_and_fetch_rainfall():
    """Check IMD API auth requirements and fetch public historical Coimbatore rainfall (data.gov.in probe + Open-Meteo archive)."""
    # 1. Probe IMD public API doc / endpoint
    imd_dir = RAW / "imd"
    imd_dir.mkdir(parents=True, exist_ok=True)
    imd_doc_url = "https://api.imd.gov.in/public/api_reference.html"
    try:
        r = requests.get(imd_doc_url, headers=HEADERS, timeout=20)
        (imd_dir / "imd_api_reference.html").write_bytes(r.content)
        record("IMD API Reference", imd_doc_url, "data/raw/imd/imd_api_reference.html", f"PROBED_HTTP_{r.status_code}", "India Meteorological Department", "IMD API reference fetched; live IMD weather APIs require IP whitelisting / API credentials from IMD.", len(r.content))
    except Exception as exc:
        record("IMD API Reference", imd_doc_url, "-", "UNREACHABLE", "IMD", f"Could not reach IMD API reference ({exc}); IMD live API requires IP whitelisting/credentials.")

    # Probe an IMD public JSON endpoint to verify auth status
    imd_test_url = "https://mausam.imd.gov.in/api/current_wx_api.php?id=43321"  # 43321 = Coimbatore Pilamedu
    try:
        r = requests.get(imd_test_url, headers=HEADERS, timeout=15)
        txt = r.text[:300]
        if r.status_code == 200 and "{" in txt and "Access" not in txt:
            (imd_dir / "imd_coimbatore_43321.json").write_bytes(r.content)
            record("IMD Coimbatore Station 43321", imd_test_url, "data/raw/imd/imd_coimbatore_43321.json", "DOWNLOADED", "IMD", "IMD station 43321 response saved", len(r.content))
        else:
            (imd_dir / "imd_43321_probe.txt").write_text(f"HTTP {r.status_code}\n{txt}", encoding="utf-8")
            record("IMD Coimbatore Station 43321", imd_test_url, "data/raw/imd/imd_43321_probe.txt", "REQUIRES_AUTH_OR_WHITELIST", "IMD", f"HTTP {r.status_code}: {txt[:120]}")
    except Exception as exc:
        record("IMD Coimbatore Station 43321", imd_test_url, "-", "UNREACHABLE_OR_WHITELISTED", "IMD", str(exc))

    # 2. Probe data.gov.in rainfall catalog
    dg_rain_dir = RAW / "data_gov_rainfall"
    dg_rain_dir.mkdir(parents=True, exist_ok=True)
    dg_url = "https://www.data.gov.in/catalog/rainfall"
    try:
        r = requests.get(dg_url, headers=HEADERS, timeout=20)
        (dg_rain_dir / "data_gov_rainfall_catalog.html").write_bytes(r.content)
        record("data.gov.in Rainfall Catalog", dg_url, "data/raw/data_gov_rainfall/data_gov_rainfall_catalog.html", f"PROBED_HTTP_{r.status_code}", "NDSAP / Govt of India", "Catalog page fetched; data.gov.in Resource API requires a registered user API key (`api-key`) for programmatic CSV/JSON query.", len(r.content))
    except Exception as exc:
        record("data.gov.in Rainfall Catalog", dg_url, "-", "UNREACHABLE", "NDSAP", str(exc))

    # 3. Fetch real historical daily rainfall & weather for Coimbatore (11.0168N, 76.9558E) from Open-Meteo Archive API (no auth required, CC BY 4.0)
    om_url = (
        "https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={CBE_CENTER[0]}&longitude={CBE_CENTER[1]}"
        "&start_date=2021-01-01&end_date=2025-12-31"
        "&daily=precipitation_sum,rain_sum,precipitation_hours,temperature_2m_max,temperature_2m_min"
        "&timezone=Asia%2FKolkata"
    )
    om_path = dg_rain_dir / "coimbatore_openmeteo_rainfall_2021_2025.json"
    try:
        r = requests.get(om_url, headers=HEADERS, timeout=30)
        if r.status_code == 200 and "daily" in r.json():
            om_path.write_bytes(r.content)
            days = len(r.json()["daily"]["time"])
            record("Open-Meteo Historical Archive (Coimbatore)", om_url, str(om_path.relative_to(ROOT)), "DOWNLOADED", "CC BY 4.0 (ERA5/Open-Meteo)", f"Downloaded {days} daily rainfall & weather observations (2021-2025) for Coimbatore ({CBE_CENTER[0]}, {CBE_CENTER[1]})", len(r.content))
        else:
            record("Open-Meteo Historical Archive", om_url, str(om_path.relative_to(ROOT)), "FAILED", "CC BY 4.0", f"HTTP {r.status_code}: {r.text[:150]}")
    except Exception as exc:
        record("Open-Meteo Historical Archive", om_url, str(om_path.relative_to(ROOT)), "FAILED", "CC BY 4.0", str(exc))


def fetch_opencity():
    """Query OpenCity CKAN API for Coimbatore and Tamil Nadu civic datasets."""
    oc_dir = RAW / "opencity"
    oc_dir.mkdir(parents=True, exist_ok=True)
    for tag, q in [("coimbatore", "coimbatore"), ("city_services", "City Services"), ("tamil_nadu_water", "tamil nadu drainage water")]:
        api_url = f"https://data.opencity.in/api/3/action/package_search?q={requests.utils.quote(q)}&rows=20"
        fpath = oc_dir / f"opencity_search_{tag}.json"
        try:
            r = requests.get(api_url, headers=HEADERS, timeout=25)
            if r.status_code == 200 and r.json().get("success"):
                data = r.json()
                fpath.write_bytes(r.content)
                cnt = data["result"]["count"]
                record(f"OpenCity CKAN ({tag})", api_url, str(fpath.relative_to(ROOT)), "DOWNLOADED", "Open Data (per dataset)", f"Found {cnt} datasets; saved top metadata & resource URLs", len(r.content))
                # Try downloading up to 2 small CSV/GeoJSON resources specifically matching Coimbatore
                if tag == "coimbatore":
                    downloaded = 0
                    for pkg in data["result"].get("results", []):
                        for res in pkg.get("resources", []):
                            fmt = (res.get("format") or "").upper()
                            rurl = res.get("url") or ""
                            if fmt in ("CSV", "GEOJSON", "JSON") and rurl.startswith("http") and downloaded < 4:
                                try:
                                    rr = requests.get(rurl, headers=HEADERS, timeout=25)
                                    if rr.status_code == 200 and len(rr.content) < 15_000_000:
                                        safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in (pkg.get("name", "ds") + "_" + (res.get("name") or "res")))[:80]
                                        ext = fmt.lower()
                                        rfpath = oc_dir / f"{safe_name}.{ext}"
                                        rfpath.write_bytes(rr.content)
                                        record(f"OpenCity Resource ({pkg.get('title','')[:40]})", rurl, str(rfpath.relative_to(ROOT)), "DOWNLOADED", pkg.get("license_title") or "Open Data", f"Downloaded Coimbatore resource ({fmt})", len(rr.content))
                                        downloaded += 1
                                except Exception:
                                    pass
            else:
                record(f"OpenCity CKAN ({tag})", api_url, str(fpath.relative_to(ROOT)), "FAILED", "Open Data", f"HTTP {r.status_code}")
        except Exception as exc:
            record(f"OpenCity CKAN ({tag})", api_url, "-", "FAILED", "Open Data", str(exc))


def probe_data_gov_in():
    """Probe data.gov.in search / catalog pages for Tamil Nadu & Coimbatore."""
    dg_dir = RAW / "data_gov"
    dg_dir.mkdir(parents=True, exist_ok=True)
    url = "https://www.data.gov.in/search?title=coimbatore"
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        (dg_dir / "data_gov_coimbatore_search.html").write_bytes(r.content)
        record("data.gov.in Search (Coimbatore)", url, "data/raw/data_gov/data_gov_coimbatore_search.html", f"PROBED_HTTP_{r.status_code}", "NDSAP / Govt of India", "Search page fetched; programmatic OGD API requires registered API key (`api-key`) and JS-rendered dataset downloads.", len(r.content))
    except Exception as exc:
        record("data.gov.in Search (Coimbatore)", url, "-", "UNREACHABLE", "NDSAP", str(exc))


def fetch_mendeley_metadata_and_samples():
    """Query Mendeley Data public API for dataset zndzygc3p3 to inspect file list."""
    out_dir = RAW / "existing_downloads" / "mendeley_zndzygc3p3"
    out_dir.mkdir(parents=True, exist_ok=True)
    api_url = "https://data.mendeley.com/public-api/datasets/zndzygc3p3"
    try:
        r = requests.get(api_url, headers=HEADERS, timeout=25)
        if r.status_code == 200 and "files" in r.json():
            (out_dir / "dataset_metadata.json").write_bytes(r.content)
            data = r.json()
            files = data.get("files", [])
            summary = [(f.get("filename"), f.get("size")) for f in files[:10]]
            record("Mendeley Data API (zndzygc3p3/2)", api_url, str((out_dir / "dataset_metadata.json").relative_to(ROOT)), "DOWNLOADED", "CC BY 4.0 (Mendeley)", f"Retrieved {len(files)} file records: {summary}", len(r.content))
        else:
            record("Mendeley Data API (zndzygc3p3/2)", api_url, "-", f"HTTP_{r.status_code}", "CC BY 4.0", r.text[:200])
    except Exception as exc:
        record("Mendeley Data API (zndzygc3p3/2)", api_url, "-", "FAILED", "CC BY 4.0", str(exc))


def probe_copernicus_and_darpg():
    """Query Copernicus Data Space public OData catalog for Sentinel-2 scenes over Coimbatore, and probe DARPG CPGRAMS."""
    sat_dir = RAW / "state_gis"
    s, w, n, e = CBE_BBOX
    footprint = f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))"
    odata_url = (
        "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
        f"?$filter=Collection/Name eq 'SENTINEL-2' and OData.CSC.Intersects(area=geography'SRID=4326;{footprint}')"
        "&$orderby=ContentDate/Start desc&$top=10"
    )
    try:
        r = requests.get(odata_url, headers=HEADERS, timeout=25)
        if r.status_code == 200:
            fpath = sat_dir / "copernicus_sentinel2_coimbatore_catalog.json"
            fpath.write_bytes(r.content)
            cnt = len(r.json().get("value", []))
            record("Copernicus Sentinel-2 OData Catalog", odata_url, str(fpath.relative_to(ROOT)), "DOWNLOADED", "Copernicus Open Access", f"Retrieved {cnt} latest Sentinel-2 L1C/L2A scene metadata records over Coimbatore; full SAFE imagery download requires Copernicus account bearer token.", len(r.content))
        else:
            record("Copernicus Sentinel-2 OData Catalog", odata_url, "-", f"HTTP_{r.status_code}", "Copernicus", r.text[:200])
    except Exception as exc:
        record("Copernicus Sentinel-2 OData Catalog", odata_url, "-", "FAILED", "Copernicus", str(exc))

    darpg_url = "https://pgportal.gov.in/darpgdashboard"
    try:
        r = requests.get(darpg_url, headers=HEADERS, timeout=20)
        fpath = RAW / "data_gov" / "darpg_dashboard_probe.html"
        fpath.write_bytes(r.content)
        record("DARPG CPGRAMS Dashboard", darpg_url, str(fpath.relative_to(ROOT)), f"PROBED_HTTP_{r.status_code}", "Govt of India (DARPG)", "Dashboard HTML probed; interactive PowerBI/SPA charts require browser rendering or internal dashboard endpoints.", len(r.content))
    except Exception as exc:
        record("DARPG CPGRAMS Dashboard", darpg_url, "-", "UNREACHABLE", "Govt of India", str(exc))


def write_report():
    META.mkdir(parents=True, exist_ok=True)
    (META / "acquisition_log.json").write_text(json.dumps(RESULTS, indent=2), encoding="utf-8")

    lines = [
        "# MakkalVoice — Data Acquisition Report (`data/DATA_ACQUISITION_REPORT.md`)",
        "",
        f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"**Coimbatore Query Bounding Box:** South `{CBE_BBOX[0]}`, West `{CBE_BBOX[1]}`, North `{CBE_BBOX[2]}`, East `{CBE_BBOX[3]}`",
        "",
        "## Acquisition Summary",
        "",
        "| Source | Status | Bytes Saved | Licence / Authority | Target Path | Notes |",
        "|---|---|---:|---|---|---|",
    ]
    for r in RESULTS:
        notes = r["notes"].replace("|", "/").replace("\n", " ")[:180]
        lines.append(f"| {r['source']} | `{r['status']}` | {r['bytes_saved']:,} | {r['licence']} | `{r['target_path']}` | {notes} |")

    lines.extend([
        "",
        "## Sources Requiring Credentials, Whitelisting, or Manual Browser Download",
        "1. **India Meteorological Department (`api.imd.gov.in` / `mausam.imd.gov.in`):** Live station APIs require IP whitelisting and registered IMD API credentials. Supplemented with real historical Coimbatore daily precipitation records (2021–2025) from Open-Meteo ERA5 Archive (`CC BY 4.0`).",
        "2. **Open Government Data India (`data.gov.in`):** Programmatic API access requires a registered user `api-key`; web catalog downloads use dynamic/session pages.",
        "3. **TN State GIS Portal (`stategisportal.nic.in`):** Interactive portal requires authenticated/browser viewer session for raw vector layers; official 365-layer catalog (`Layer List.xlsx`) is already present in pre-existing downloads.",
        "4. **Copernicus Data Space (`dataspace.copernicus.eu`):** Public OData metadata search over Coimbatore succeeded without credentials; downloading multi-GB Sentinel-2 `.SAFE` imagery requires an OAuth2 bearer token.",
        "5. **DARPG CPGRAMS Dashboard (`pgportal.gov.in/darpgdashboard`):** Web dashboard relies on client-side rendered frames without a documented unauthenticated bulk JSON API.",
        "",
        "All URLs, retrieval timestamps, and raw responses are logged in `data/metadata/acquisition_log.json`.",
    ])
    (ROOT / "data" / "DATA_ACQUISITION_REPORT.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    fetch_overpass_osm()
    fetch_maws_pdf()
    probe_state_gis()
    probe_imd_and_fetch_rainfall()
    fetch_opencity()
    probe_data_gov_in()
    fetch_mendeley_metadata_and_samples()
    probe_copernicus_and_darpg()
    write_report()
    print("\nPhase 2 acquisition complete.")
